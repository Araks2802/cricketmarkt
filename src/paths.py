"""Where each gender's data lives. Men's is the default; set CM_GENDER=female for the women's site.

  men:   data/raw, data/clean, data/cache                 -> dist/
  women: data/raw_women, data/clean_women, data/cache_women -> dist/women/
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WOMEN = os.environ.get('CM_GENDER', 'male') == 'female'
GENDER = 'female' if WOMEN else 'male'
SFX = '_women' if WOMEN else ''
RAW = ROOT / 'data' / f'raw{SFX}'
CLEAN = ROOT / 'data' / f'clean{SFX}'
CACHE = ROOT / 'data' / f'cache{SFX}'
BASE = '/women' if WOMEN else ''          # address prefix on the site
