"""Read a conservative subset of registry lockfiles. Never use project URLs for downloads."""
import base64
from dataclasses import dataclass
import json
import re
import xml.etree.ElementTree as ET

import migration_environment as setup
import migration_import as importer
from migration_validation import version_matches

MANAGERS = {**setup.NODE, 'packages.lock.json':'NuGet', 'cargo.lock':'Cargo'}
MANAGERS.pop('bun.lock')
MANAGERS.pop('bun.lockb')
NODE = ('npm','pnpm','yarn')
REGISTRY = {'Cargo':'static.crates.io', 'NuGet':'api.nuget.org'}
ID = r'[a-zA-Z0-9_-][a-zA-Z0-9._-]{0,119}'
VERSION = r'[0-9]{1,6}(?:\.[0-9]{1,6}){2}'
LIMIT = 500


@dataclass(frozen=True,order=True)
class Package:
    name: str
    version: str
    digest: str

    def filename(self,manager):
        if manager=='NuGet':
            return f'{self.name.lower()}.{self.version}.nupkg'
        if manager=='Cargo':
            return f'{self.name}-{self.version}.crate'
        return f'{self.name.replace("/","-").lstrip("@")}-{self.version}.tgz'

    def url(self,manager):
        if manager=='NuGet':
            return f'https://api.nuget.org/v3-flatcontainer/{self.name.lower()}/{self.version}/{self.filename(manager)}'
        if manager=='Cargo':
            return f'https://static.crates.io/crates/{self.name}/{self.filename(manager)}'
        return f'https://registry.npmjs.org/{self.name}/-/{self.name.split("/")[-1]}-{self.version}.tgz'


def package(manager,name,version,integrity):
    pattern = f'(?:@{ID}/)?{ID}' if manager in NODE else ID
    if not re.fullmatch(pattern,name) or not re.fullmatch(VERSION,version):
        raise ValueError('Only portable registry names and stable three-part versions are supported.')
    importer.validate_name(name)
    if manager=='Cargo':
        if not re.fullmatch('[0-9a-f]{64}',integrity):
            raise ValueError('Expected a Cargo SHA-256 checksum.')
        digest = integrity
    else:
        if manager in NODE:
            if not integrity.startswith('sha512-'):
                raise ValueError('Expected SHA-512 integrity for every Node package.')
            integrity = integrity[7:]
        digest = base64.b64decode(integrity,validate=True).hex()
        if len(digest)!=128:
            raise ValueError('Invalid SHA-512 package digest.')
    return Package(name,version,digest)


def node_entries(manager,text):
    if manager=='npm':
        obj = json.loads(text)
        if obj['lockfileVersion'] not in (2,3):
            raise ValueError('Use npm lockfile version 2 or 3.')
        for key,row in obj['packages'].items():
            if not key:
                continue
            if not key.startswith('node_modules/') or row.get('link') or row.get('inBundle'):
                raise ValueError('Workspace links and bundled packages require manual setup.')
            yield package(manager,key[len('node_modules/'):],row['version'],row['integrity'])
        return
    if manager=='pnpm':
        if not re.search(r'''(?m)^lockfileVersion: ['"]?9\.0['"]?\s*$''',text):
            raise ValueError('Expected pnpm lockfile v9.')
        section = re.search(r'(?ms)^packages:\s*\n(.*?)(?=^\S|\Z)',text)
        if not section:
            raise ValueError('Missing pnpm packages.')
        blocks = re.split(r'(?m)^  (?=\S)',section[1])
        for block in blocks[1:]:
            key,_,body = block.partition('\n')
            name,_,version = key.strip().removesuffix(':').strip("'\"").rpartition('@')
            match = re.search(r'integrity:\s*(sha512-[A-Za-z0-9+/=]+)',body)
            if not match or 'tarball:' in body:
                raise ValueError('Unsupported pnpm package source.')
            yield package(manager,name,version,match[1])
        return
    if '# yarn lockfile v1' not in text:
        raise ValueError('Only Yarn Classic lockfiles are supported.')
    for block in re.split(r'(?m)^(?=[^\s#])',text)[1:]:
        header,_,body = block.partition('\n')
        name = header.strip('"').split('@',2 if header.startswith('"@') or header.startswith('@') else 1)
        version = re.search(r'(?m)^  version "([^"]+)"',body)
        digest = re.search(r'(?m)^  integrity (\S+)',body)
        if not version or not digest:
            raise ValueError('Incomplete Yarn Classic lock entry.')
        yield package(manager,'@'.join(name[:-1]),version[1],digest[1])


def check_node(data,versions,*,root=False):
    if data.get('workspaces') or data.get('bundledDependencies') or data.get('bundleDependencies'):
        raise ValueError('Workspaces and bundled dependencies need manual setup.')
    for group in ('dependencies','optionalDependencies','peerDependencies') + (('devDependencies',) if root else ()):
        for name,spec in data.get(group,{}).items():
            if name not in versions or not spec or (spec!='*' and version_matches('npm',spec,versions[name]) is not True):
                raise ValueError('Missing, incompatible or unsupported Node dependency. Check the original lockfile.')


def check_native(manager,manifest,packages):
    if manager=='NuGet':
        if '<!DOCTYPE' in manifest or '\0' in manifest:
            raise ValueError('Unsupported project XML.')
        versions = {p.name.casefold():p.version for p in packages}
        for element in ET.fromstring(manifest).iter():
            tag = element.tag.split('}')[-1]
            if tag=='ProjectReference':
                raise ValueError('Project references require manual restore.')
            if tag=='PackageReference':
                name = element.get('Include','').casefold()
                spec = element.get('Version') or element.findtext('{*}Version')
                if not spec or versions.get(name)!=spec:
                    raise ValueError('Use static package references matching the NuGet lock.')
    else:
        obj = setup.portability.intel.tomllib.loads(manifest)
        for group in ('dependencies','dev-dependencies','build-dependencies'):
            for name,spec in obj.get(group,{}).items():
                if isinstance(spec,dict):
                    if spec.keys() & {'git','path','workspace','registry','package'}:
                        raise ValueError('Non-registry or aliased Cargo dependency.')
                    spec = spec.get('version','')
                if re.fullmatch(VERSION,spec):
                    spec = '^'+spec
                if not spec or not any(p.name==name and version_matches('npm',spec,p.version) is True for p in packages):
                    raise ValueError('Check Cargo version requirements against the selected lock.')


def parse(manager,text,manifest):
    try:
        if manager in NODE:
            rows = node_entries(manager,text)
        elif manager=='NuGet':
            rows = (package(manager,name,item['resolved'],item['contentHash'])
                    for group in json.loads(text)['dependencies'].values() for name,item in group.items())
        elif manager=='Cargo':
            if not setup.portability.intel.tomllib:
                raise ValueError('Cargo provisioning requires Python 3.11 or newer.')
            rows = []
            for item in setup.portability.intel.tomllib.loads(text)['package']:
                if 'source' not in item:
                    continue  # Project itself, never copied from a registry.
                if item['source']!='registry+https://github.com/rust-lang/crates.io-index':
                    raise ValueError('Only crates.io sources are supported.')
                rows.append(package(manager,item['name'],item['version'],item['checksum']))
        else:
            raise ValueError('Unknown package manager.')
        found = {}
        for item in rows:
            key = item.filename(manager).casefold() if manager=='Cargo' else item.name.casefold()
            if key in found and found[key]!=item:
                raise ValueError('Multiple versions or conflicting checksums require manual setup.')
            found[key] = item
            if len(found)>LIMIT:
                raise ValueError('Select a smaller component.')
        if not found or len({p.filename(manager).casefold() for p in found.values()})!=len(found):
            raise ValueError('No supported packages or ambiguous artifact filenames.')
        if manager in NODE:
            check_node(json.loads(manifest),{p.name:p.version for p in found.values()},root=True)
        else:
            check_native(manager,manifest,found.values())
        return tuple(sorted(found.values()))
    except (TypeError,KeyError,AttributeError,RecursionError) as exc:
        raise ValueError('Malformed or unsupported package lock. Review it manually.') from exc
