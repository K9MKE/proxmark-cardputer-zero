from .bandflow import BandScreen
from ..pm3 import commands as C
from ..pm3.models import Band


class HFScreen(BandScreen):
    BAND = Band.HF
    SEARCH_CMD = C.HF_SEARCH
    TITLE_TXT = "HF 13.56 MHz"
