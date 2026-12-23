"""Quiz TV source paks for costume building, including region-only costumes.

The builder finds costume files as BZ3_<CHAR>/<Cap><n>.*, so USA-only costumes (Vadar_US1, Sakura_US1, ...) are
exposed here under spare numbers: a read-only view of the USA GLOBAL.PAK where e.g. Vadar_US1.* reads as Vadar5.*.
"""
import zipfile, paths

USROOT = paths.QTV_US
D = 'Global/GRAPHICS/BZ3_CONTESTANTS/BZ3_%s/'
# (TV char, USA file stem) -> number it is exposed as
US_COSTUMES = {('VADAR', 'Vadar_US1'): 5, ('VADAR', 'Vadar_US2'): 6, ('SAKURA', 'Sakura_US1'): 5}
# portrait for each exposed costume (all present in the EU ContSel.ete)
US_PORTRAITS = {('VADAR', 5): 'BZ3_GUI_COSTUME_SEL_Vader_US', ('VADAR', 6): 'BZ3_GUI_COSTUME_SEL_Vader_A_US',
                ('SAKURA', 5): 'BZ3_GUI_COSTUME_SEL_Sakura_US'}


class USView:
    """Only the exposed USA costumes are renamed; the USA originals of numbered costumes stay hidden behind the
    alias so `tvname(z, ch, 1, ..)` can't pick Vadar_US1 by accident."""

    def __init__(self):
        self.z = zipfile.ZipFile(USROOT + 'GLOBAL.PAK')
        self.alias = {}
        real = set(self.z.namelist())
        for (ch, stem), v in US_COSTUMES.items():
            cap = stem.split('_')[0]
            for n in real:
                if n.startswith(D % ch + stem + '.'):
                    ext = n.rsplit('.', 1)[1]
                    self.alias[D % ch + '%s%d.%s' % (cap, v, ext)] = n
        hidden = set(self.alias.values())
        self._names = [n for n in self.z.namelist() if n not in hidden] + sorted(self.alias)

    def namelist(self):
        return list(self._names)

    def read(self, n):
        return self.z.read(self.alias.get(n, n))

    def close(self):
        self.z.close()
