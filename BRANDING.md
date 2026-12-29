# Berserk Studios tool branding

Use **Berserk Studios** as the publisher and keep each tool’s own name recognizable. Library Sorter is the reference implementation.

- Keep the studio skull and name visible when switching pages. Use the skull for window icons and display the product name and version in the window title.
- Bundle the transparent PNG locally. This copy is a monochrome 128 px derivative of `assets/skull-idle.png` from the Berserk Studios storefront repository (`streamsnipepluto-arch/berserk-website`). Preserve the skull’s proportions and transparent background.
- For another Tk tool, copy `berserk_brand.py` and `berserk-studios.png` together, set PRODUCT and VERSION, and call install once on the persistent 179 px sidebar. Include the PNG in packaged builds.
- For command-line tools and plain text exports, include the studio and product names in the heading. Keep machine data, recovery paths and existing user settings stable.
- Before release, launch offline, check every page at minimum window size and verify the logo in the README, app and dialogs that support icons.
