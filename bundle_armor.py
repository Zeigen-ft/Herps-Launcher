from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from io import BytesIO

def append(engine):
    data=BytesIO()
    with ZipFile(data,'w',ZIP_DEFLATED) as z:
        for name in ['reader.py','convert.py','setup.py']:
            z.write(Path('armor')/name, '__main__.py' if name=='setup.py' else name)
    with ZipFile(engine,'a',ZIP_DEFLATED) as z:
        z.writestr('armor.pyz',data.getvalue())
        z.write('armor/README.txt','README.txt')
        z.writestr('Setup-Armor.cmd', Path('armor/Setup-Armor.cmd').read_text().replace('\n','\r\n'))
