"""Shared offline identity for Berserk Studios desktop tools."""
from pathlib import Path

STUDIO = 'Berserk Studios'
PRODUCT = 'Library Sorter'
VERSION = '05.53-pilot'
TITLE = f'{STUDIO}  /  {PRODUCT}  /  {VERSION}'
LOGO = Path(__file__).with_name('berserk-studios.png')


def install(root, rail, background, foreground, accent):
    """Keep the logo outside the page stack and give child windows the same icon."""
    import tkinter as tk
    root.title(TITLE)
    header = tk.Canvas(rail, height=106, bg=background, highlightthickness=0)
    header.pack(fill='x')
    try:
        original = tk.PhotoImage(master=root, file=str(LOGO))
        header.logo = original.subsample(2)
        header.create_image(37, 39, image=header.logo)
        root.iconphoto(True, original, header.logo, original.subsample(4), original.subsample(8))
    except tk.TclError:
        # A missing asset or unsupported window manager must never block recovery.
        if not hasattr(header, 'logo'):
            header.create_text(37, 39, text='BS', font=('Segoe UI', -24, 'bold'), fill=accent)
    header.create_text(73, 30, text='BERSERK', font=('Segoe UI', -18, 'bold'),
                       anchor='w', fill=foreground)
    header.create_text(74, 50, text='S T U D I O S', font=('Segoe UI', -12, 'bold'),
                       anchor='w', fill=accent)
    header.create_text(89, 86, text=PRODUCT, font=('Segoe UI', -16, 'bold'), fill=foreground)
    return header
