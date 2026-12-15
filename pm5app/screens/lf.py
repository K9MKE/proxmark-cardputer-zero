from .bandflow import BandScreen
from ..pm3 import commands as C
from ..pm3.models import Band


class LFScreen(BandScreen):
    BAND = Band.LF
    SEARCH_CMD = C.LF_SEARCH
    TITLE_TXT = "LF 125 kHz"
