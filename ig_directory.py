"""Build data/ig_directory.json: Korean beauty brands -> verified official Instagram accounts.

The live search uses it for suggestions ("에스" -> 에스쁘아 @espoir_makeup, 에스트라 ...), so nobody has to know the exact handle.
Instagram has no account search API, so each brand lists likely handles and Business Discovery confirms which one exists
(and has enough followers to be the real brand). A verified handle is tried first next time (one call), which also refreshes followers and the picture.
Needs IG_TOKEN and IG_USER_ID. Run: python ig_directory.py
"""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

GRAPH = "https://graph.facebook.com/v21.0/"
OUT = Path(__file__).parent / "data" / "ig_directory.json"
MIN_FOLLOWERS = 5000

# brand (Korean), English name, handle guesses in order
CANDIDATES = [
    ("메디큐브", "medicube", ["medicube_korea", "medicube_global"]),
    ("달바", "d'Alba", ["dalba_global", "dalba_kr"]),
    ("토리든", "Torriden", ["torriden_official", "torriden_global"]),
    ("아누아", "ANUA", ["anua_kr", "anua.global"]),
    ("라운드랩", "ROUND LAB", ["roundlab_official", "roundlab.official", "roundlab.global"]),
    ("닥터지", "Dr.G", ["dr.g_official", "drg_official"]),
    ("에스트라", "AESTURA", ["aestura.official", "aestura_global"]),
    ("클리오", "CLIO", ["clio_official", "clio_global_official"]),
    ("롬앤", "rom&nd", ["romandyou", "romand_global"]),
    ("마녀공장", "ma:nyo", ["manyo_global", "manyo_official", "manyofactory_official", "manyo_kr", "manyofactory", "manyo.official"]),
    ("에스쁘아", "espoir", ["espoir_makeup", "espoir_official", "espoir.official"]),
    ("이니스프리", "innisfree", ["innisfreeofficial", "innisfree_kr", "innisfree.kr"]),
    ("설화수", "Sulwhasoo", ["sulwhasoo_official", "sulwhasoo.official", "sulwhasoo_kr"]),
    ("라네즈", "LANEIGE", ["laneige_kr", "laneige_official", "laneige.kr"]),
    ("에뛰드", "ETUDE", ["etudeofficial", "etude_official", "etude.official"]),
    ("헤라", "HERA", ["hera.official", "hera_official", "heraofficial"]),
    ("아이오페", "IOPE", ["iope_official", "iope.official", "iope_kr"]),
    ("미샤", "MISSHA", ["missha.official", "missha_official", "missha_kr"]),
    ("페리페라", "peripera", ["peripera_official", "peripera.official"]),
    ("쓰리씨이", "3CE", ["3ce_official", "3ceofficial", "3ce.official"]),
    ("힌스", "hince", ["hince_official", "hince.official", "hince_kr"]),
    ("어뮤즈", "AMUSE", ["amuse.official", "amuse_official", "amuse_kr"]),
    ("웨이크메이크", "WAKEMAKE", ["wakemake_official", "wakemake.official"]),
    ("삐아", "BBIA", ["bbia_official", "bbia.official"]),
    ("투쿨포스쿨", "too cool for school", ["toocoolforschool_official", "toocoolforschool"]),
    ("데이지크", "dasique", ["dasique_official", "dasique.official", "dasique"]),
    ("릴리바이레드", "lilybyred", ["lilybyred_official", "lilybyred"]),
    ("코스알엑스", "COSRX", ["cosrx_official", "cosrx"]),
    ("닥터자르트", "Dr.Jart+", ["drjart_kr", "drjart", "drjart_official"]),
    ("조선미녀", "Beauty of Joseon", ["beautyofjoseon_official", "beautyofjoseon"]),
    ("스킨1004", "SKIN1004", ["skin1004official", "skin1004_official", "skin1004"]),
    ("넘버즈인", "numbuzin", ["numbuzin_official", "numbuzin.official", "numbuzin"]),
    ("바이오던스", "BIODANCE", ["biodance_official", "biodance.official", "biodance"]),
    ("메디힐", "MEDIHEAL", ["mediheal_official", "mediheal.official", "mediheal_kr"]),
    ("에이프릴스킨", "APRILSKIN", ["aprilskin_official", "aprilskin", "aprilskin_kr"]),
    ("구달", "goodal", ["goodal_official", "goodal.official", "goodal"]),
    ("비플레인", "beplain", ["beplain_official", "beplain.official", "beplain"]),
    ("라카", "LAKA", ["laka.official", "laka_official", "laka"]),
    ("네이처리퍼블릭", "NATURE REPUBLIC", ["naturerepublic_kr", "naturerepublic_official"]),
    ("더페이스샵", "THE FACE SHOP", ["thefaceshop_official", "thefaceshop", "thefaceshop_kr"]),
    ("토니모리", "TONYMOLY", ["tonymoly_official", "tonymoly"]),
    ("홀리카홀리카", "Holika Holika", ["holikaholika_official", "holikaholika"]),
    ("스킨푸드", "SKINFOOD", ["skinfood_official", "skinfood"]),
    ("일리윤", "ILLIYOON", ["illiyoon_official", "illiyoon"]),
    ("라로슈포제", "La Roche-Posay", ["larocheposay_kr", "larocheposaykr"]),
    ("아벤느", "Avene", ["avene_kr", "avenekorea"]),
    ("키엘", "Kiehl's", ["kiehlskorea", "kiehls_korea"]),
    ("셀퓨전씨", "CELL FUSION C", ["cellfusionc_official", "cellfusionc"]),
    ("메이크프렘", "make p:rem", ["makeprem_official", "makeprem"]),
    ("웰라쥬", "Wellage", ["wellage_official", "wellage.official"]),
    ("정샘물", "JUNGSAEMMOOL", ["jungsaemmool_official", "jungsaemmool"]),
    ("에이지투웨니스", "AGE 20'S", ["age20s_official", "age20s"]),
    ("리쥬란", "REJURAN", ["rejuran_official", "rejuran.official", "rejuran"]),
    ("아비브", "Abib", ["abib.official", "abib_official", "abib"]),
    ("브링그린", "BRING GREEN", ["bringgreen_official", "bringgreen"]),
    ("라운드어라운드", "round A'round", ["roundaround_official", "roundaround"]),
    ("퓌", "fwee", ["fwee_official", "fwee.official", "fwee"]),
    ("어퓨", "A'PIEU", ["apieu_official", "apieu"]),
    ("에스네이처", "S.NATURE", ["snature_official", "snature.official"]),
    ("닥터디퍼런트", "Dr.Different", ["drdifferent_official", "drdifferent"]),
    ("메이블린", "Maybelline", ["maybelline_kr", "maybellinekorea"]),
    ("맥", "MAC", ["maccosmeticskorea", "maccosmetics_kr"]),
    ("나스", "NARS", ["narskorea", "nars_korea"]),
    ("에스티로더", "Estee Lauder", ["esteelauderkr", "esteelauder_kr"]),
    ("잇츠스킨", "It's skin", ["itsskin_official", "itsskin.global"]),
    ("바닐라코", "BANILA CO", ["banilaco_official", "banilaco.official", "banilaco_kr"]),
    ("랑콤", "Lancome", ["lancomekr", "lancome_kr"]),
    ("디올뷰티", "Dior Beauty", ["diorbeauty_kr", "diorbeautykr"]),
]


def discover(token, ig_user, handle):
    fields = f"business_discovery.username({handle}){{username,name,profile_picture_url,followers_count}}"
    url = GRAPH + ig_user + "?" + urllib.parse.urlencode({"fields": fields, "access_token": token})
    with urllib.request.urlopen(url, timeout=20) as r:
        return json.load(r).get("business_discovery")


def main():
    token, ig_user = os.environ.get("IG_TOKEN", "").strip().strip('"'), os.environ.get("IG_USER_ID", "").strip()
    if not token or not ig_user:
        sys.exit("IG_TOKEN / IG_USER_ID not set")
    old = {}
    if OUT.exists():
        old = {r["brand"]: r for r in json.loads(OUT.read_text(encoding="utf-8")).get("brands", [])}
    out, calls = [], 0
    for brand, en, guesses in CANDIDATES:
        prev = old.get(brand)
        tries = ([prev["handle"]] if prev else []) + [g for g in guesses if not prev or g != prev["handle"]]
        found = None
        for h in tries:
            calls += 1
            try:
                acc = discover(token, ig_user, h)
            except urllib.error.HTTPError as e:
                if e.code != 400:
                    print(f"@{h}: HTTP {e.code}")
                acc = None
            time.sleep(0.4)
            if acc and (acc.get("followers_count") or 0) >= MIN_FOLLOWERS:
                found = acc
                break
        if found:
            out.append({"brand": brand, "en": en, "handle": found["username"], "name": found.get("name"),
                        "followers": found.get("followers_count"), "picture": found.get("profile_picture_url")})
            print(f"{brand}: @{found['username']} ({found.get('followers_count')})")
        else:
            print(f"{brand}: not found ({', '.join(tries)})")
    out.sort(key=lambda r: -(r.get("followers") or 0))
    OUT.write_text(json.dumps({"brands": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(out)}/{len(CANDIDATES)} brands verified, {calls} API calls")


if __name__ == "__main__":
    main()
