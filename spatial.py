"""World coordinates, sparse saved positions and a zoomable spatial index."""
from contextlib import closing
from math import cos, sin, tau, floor, isfinite
import sqlite3

GAP = 164
LIMIT = 10_000_000


def valid(point):
    return all(isinstance(n,(float,int)) and isfinite(n) and abs(n)<=LIMIT for n in point)


class Layouts:
    def __init__(self,directory):
        self.path = directory / 'spatial.sqlite3'

    def access(self,sql,args):
        with closing(sqlite3.connect(self.path,timeout=.25)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS positions(
                volume TEXT, parent TEXT, child TEXT, x REAL, y REAL,
                PRIMARY KEY(volume,parent,child))""")
            return db.execute(sql,args).fetchall()

    def read(self,key):
        if not self.path.exists():
            return {}
        rows = self.access('SELECT child,x,y FROM positions WHERE volume=? AND parent=?',key)
        return {name:(x,y) for name,x,y in rows if valid((x,y))}

    def put(self,key,name,point):
        if not valid(point):
            raise ValueError('Invalid position')
        self.access('INSERT OR REPLACE INTO positions VALUES(?,?,?,?,?)',(*key,name,*point))

    def clear(self,key):
        self.access('DELETE FROM positions WHERE volume=? AND parent=?',key)


class Camera:
    def __init__(self,x=0,y=0,scale=1):
        self.x,self.y,self.scale = x,y,scale

    def screen(self,x,y):
        return (x-self.x)*self.scale,(y-self.y)*self.scale

    def world(self,x,y):
        return self.x+x/self.scale,self.y+y/self.scale

    def zoom(self,x,y,factor):
        # Keep the world coordinate under the pointer stationary.
        a,b = self.world(x,y)
        self.scale = min(4,max(.00001,self.scale*factor))
        self.x,self.y = a-x/self.scale,b-y/self.scale


def slots():
    ring = 1
    while True:
        count = 6*ring
        for i in range(count):
            angle = tau*i/count + (0 if ring%2 else tau/(2*count))
            yield 174*ring*cos(angle),174*ring*sin(angle)
        ring += 1


def cell(point,step=GAP):
    return tuple(floor(n/step) for n in point)


class Space:
    def __init__(self,names,saved):
        self.points = {-1:(0,0)}
        self.grid = {(0,0):{-1}}
        self.groups = {}
        self.rejected = False
        for i,name in enumerate(names):
            if name in saved:
                if self.free(i,saved[name]):
                    self.place(i,saved[name])
                else:
                    self.rejected = True
        pool = slots()
        for i in range(len(names)):
            if i not in self.points:
                point = next(pool)
                while not self.free(i,point):
                    point = next(pool)
                self.place(i,point)

    def free(self,index,point):
        if not valid(point):
            return False
        x,y = point
        a,b = cell(point)
        for j in range(a-1,a+2):
            for k in range(b-1,b+2):
                for i in self.grid.get((j,k),()):
                    u,v = self.points[i]
                    if i!=index and (x-u)**2+(y-v)**2<GAP**2:
                        return False
        return True

    def place(self,index,point):
        if index in self.points:
            key = cell(self.points[index])
            self.grid[key].remove(index)
            if not self.grid[key]:
                del self.grid[key]
        self.points[index] = point
        self.grid.setdefault(cell(point),set()).add(index)
        self.groups.clear()

    def move(self,index,point):
        if index<0 or not self.free(index,point):
            return False
        self.place(index,point)
        return True

    def fit(self,w,h):
        xs,ys = zip(*self.points.values())
        left,right,top,bottom = min(xs),max(xs),min(ys),max(ys)
        return Camera((left+right)/2,(top+bottom)/2,
                      min(1.35,w/(right-left+172),max(1,h-72)/(bottom-top+144)))

    def visible(self,camera,w,h):
        # Cluster distant nodes. Clusters have no file actions.
        step = GAP
        while step*camera.scale<30:
            step *= 2
        if step>GAP and step not in self.groups:
            group = {}
            for i,p in self.points.items():
                if i>=0:
                    group.setdefault(cell(p,step),[]).append(i)
            self.groups[step] = group
        index = self.grid if step==GAP else self.groups[step]
        x0,y0 = cell(camera.world(-w/2,-h/2),step)
        x1,y1 = cell(camera.world(w/2,h/2),step)
        for x in range(x0-1,x1+2):
            for y in range(y0-1,y1+2):
                members = index.get((x,y))
                if not members:
                    continue
                if step>GAP and len(members)>1:
                    yield None,((x+.5)*step,(y+.5)*step),len(members)
                else:
                    for i in members:
                        if i>=0:
                            yield i,self.points[i],1
