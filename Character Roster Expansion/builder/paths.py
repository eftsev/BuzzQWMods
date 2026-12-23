"""Where the player's own games and the work folder are (set by build.py, inherited by its worker processes)."""
import os
_e = lambda n: os.environ['ROSTER_' + n].replace('\\', '/').rstrip('/') + '/'
G = 'disc/PS3_GAME/USRDIR/GAME/'
WORK = _e('WORK')          # temporary folder
BASE = _e('BASE')          # the prepared Quiz World: BuzzPrepare/game/runtime (only read)
UMQ = _e('UMQ') + 'PS3_GAME/USRDIR/GAME/'
QTV_EU = _e('QTV_EU') + 'PS3_GAME/USRDIR/GAME/'
QTV_US = _e('QTV_US') + 'PS3_GAME/USRDIR/GAME/'
TOOLS = _e('TOOLS')        # BuzzPrepare/build-files/tools/questions
