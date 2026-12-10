from pathlib import Path
import urllib.request

ROOT = Path("assets/fonts")
FILES = {
    "Inter.ttf": "ofl/inter/Inter%5Bopsz,wght%5D.ttf",
    "JetBrainsMono.ttf": "ofl/jetbrainsmono/JetBrainsMono%5Bwght%5D.ttf",
    "NotoSansArabic.ttf": "ofl/notosansarabic/NotoSansArabic%5Bwdth,wght%5D.ttf",
    "NotoSansArabic.LICENSE.txt": "ofl/notosansarabic/OFL.txt",
    "AmiriQuran.ttf": "ofl/amiriquran/AmiriQuran-Regular.ttf",
    "Inter.LICENSE.txt": "ofl/inter/OFL.txt",
    "JetBrainsMono.LICENSE.txt": "ofl/jetbrainsmono/OFL.txt",
    "AmiriQuran.LICENSE.txt": "ofl/amiriquran/OFL.txt",
}


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    for target, source in FILES.items():
        path = ROOT / target
        if not path.exists():
            urllib.request.urlretrieve("https://raw.githubusercontent.com/google/fonts/main/" + source, path)


if __name__ == "__main__":
    main()
