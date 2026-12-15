"""Proxmark5 Cardputer app."""
# Single source of truth for the app version. packaging/build-deb.sh stamps
# this to match the .deb version so they can never drift, and the app logs it
# at startup and shows it in Settings — so you can always confirm which build
# is actually running.
__version__ = "0.5.8"
