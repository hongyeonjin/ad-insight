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
MISSES = Path(__file__).parent / "data" / "ig_directory_misses.json"
# Business Discovery allows about 200 calls an hour for this app (the live search uses some too),
# so one run makes at most this many. Verified brands go first (one call each); the rest wait for the next run.
MAX_CALLS = 160
RETRY_DAYS = 30  # a handle that didn't exist is tried again only after this many days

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
    ("마녀공장", "ma:nyo", ["manyo_factory", "manyofactory_kr", "manyo.kr", "manyo_global", "manyo_official", "manyofactory_official", "manyo_kr", "manyofactory", "manyo.official"]),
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
    ("어뮤즈", "AMUSE", ["amuse.seoul", "amuse_seoul", "amuseofficial", "amuse.official", "amuse_official", "amuse_kr"]),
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
    ("에이프릴스킨", "APRILSKIN", ["aprilskin.official", "aprilskin_global", "aprilskin_official", "aprilskin", "aprilskin_kr"]),
    ("구달", "goodal", ["goodal_official", "goodal.official", "goodal"]),
    ("비플레인", "beplain", ["beplain_official", "beplain.official", "beplain"]),
    ("라카", "LAKA", ["laka.official", "laka_official", "laka"]),
    ("네이처리퍼블릭", "NATURE REPUBLIC", ["naturerepublic_kr", "naturerepublic_official"]),
    ("더페이스샵", "THE FACE SHOP", ["thefaceshop_official", "thefaceshop", "thefaceshop_kr"]),
    ("토니모리", "TONYMOLY", ["tonymoly_official", "tonymoly"]),
    ("홀리카홀리카", "Holika Holika", ["holikaholika_official", "holikaholika"]),
    ("스킨푸드", "SKINFOOD", ["skinfood_official", "skinfood"]),
    ("일리윤", "ILLIYOON", ["illiyoon_official", "illiyoon"]),
    ("라로슈포제", "La Roche-Posay", ["larocheposay.kr", "larocheposay_korea", "larocheposay_kr", "larocheposaykr"]),
    ("아벤느", "Avene", ["avene_korea", "avene.kr", "avene_kr", "avenekorea"]),
    ("키엘", "Kiehl's", ["kiehlskorea", "kiehls_korea"]),
    ("셀퓨전씨", "CELL FUSION C", ["cellfusionc_kr", "cellfusionc.official", "cellfusionc_official", "cellfusionc"]),
    ("메이크프렘", "make p:rem", ["makeprem_official", "makeprem"]),
    ("웰라쥬", "Wellage", ["wellage_official", "wellage.official"]),
    ("정샘물", "JUNGSAEMMOOL", ["jsmbeauty_", "jsmbeauty_global", "jungsaemmool_official"]),
    ("에이지투웨니스", "AGE 20'S", ["age20s_official", "age20s"]),
    ("리쥬란", "REJURAN", ["rejuran_healer", "rejuran_global", "rejuranhealer", "rejuran_official", "rejuran.official", "rejuran"]),
    ("아비브", "Abib", ["abib.official", "abib_official", "abib"]),
    ("브링그린", "BRING GREEN", ["bringgreen_official", "bringgreen"]),
    ("라운드어라운드", "round A'round", ["roundaround_official", "roundaround"]),
    ("퓌", "fwee", ["fwee.kr", "fwee_kr", "fweeofficial", "fwee_official", "fwee.official", "fwee"]),
    ("어퓨", "A'PIEU", ["apieu_cosmetics", "apieu_kr", "apieu_official", "apieu"]),
    ("에스네이처", "S.NATURE", ["snature_kr", "s.nature_official", "snature_official", "snature.official"]),
    ("닥터디퍼런트", "Dr.Different", ["drdifferent_official", "drdifferent"]),
    ("메이블린", "Maybelline", ["maybellinekr", "maybelline.kr", "maybelline_kr", "maybellinekorea"]),
    ("맥", "MAC", ["maccosmeticskorea", "maccosmetics_kr"]),
    ("나스", "NARS", ["narskr", "nars.korea", "narskorea", "nars_korea"]),
    ("에스티로더", "Estee Lauder", ["esteelauderkr", "esteelauder_kr"]),
    ("잇츠스킨", "It's skin", ["itsskin_official", "itsskin.global"]),
    ("바닐라코", "BANILA CO", ["banilaco_official", "banilaco.official", "banilaco_kr"]),
    ("랑콤", "Lancome", ["lancome.kr", "lancomekorea", "lancomeofficial_kr", "lancomekr", "lancome_kr"]),
    ("디올뷰티", "Dior Beauty", ["diorbeautykorea", "dior.beauty.kr", "diorbeauty_kr", "diorbeautykr"]),
    # 2026-12-16: more Korean beauty brands (and a few brands 연진 works with). Guesses; the script keeps only verified ones.
    ("티젠", "TEAZEN", ["teazenofficial", "teazen_official", "teazen.official", "teazen"]),
    ("한율", "HANYUL", ["hanyul_kr", "hanyulofficial", "hanyul_official", "hanyul.official"]),
    ("프리메라", "primera", ["primera_official", "primera.official"]),
    ("마몽드", "Mamonde", ["mamonde_official", "mamonde_kr", "mamonde"]),
    ("려", "Ryo", ["ryo_hair", "ryo_kr", "ryo_official", "ryo.official", "ryohair"]),
    ("미쟝센", "mise en scene", ["miseenscene.official", "miseensceneofficial", "miseenscene_official", "miseenscene_kr"]),
    ("해피바스", "HAPPY BATH", ["happybath.official", "happybath_", "happybath_official", "happybath_kr"]),
    ("바이탈뷰티", "VITAL BEAUTIE", ["vitalbeautie_official", "vitalbeautie"]),
    ("라보에이치", "LABO-H", ["labo_h.official", "laboh.official", "laboh_official", "labo_h_official"]),
    ("비레디", "BE READY", ["beready_official", "beready.official"]),
    ("후", "Whoo", ["whoo_official", "thehistoryofwhoo", "whoo.official"]),
    ("숨37", "su:m37", ["sum37_official", "sum37official"]),
    ("오휘", "O HUI", ["ohui_official", "ohui.official"]),
    ("빌리프", "belif", ["belif_korea", "belif.official", "belif_official", "belifofficial", "belif_kr"]),
    ("차앤박", "CNP", ["cnp_korea", "cnp.official", "cnplab", "cnp_official", "cnplaboratory", "cnp_laboratory"]),
    ("VDL", "VDL", ["vdl_cosmetics", "vdl.official", "vdlofficial", "vdl_official", "vdlcosmetics"]),
    ("피지오겔", "Physiogel", ["physiogel_kr", "physiogel_korea"]),
    ("닥터그루트", "Dr.Groot", ["dr.groot_official", "drgroot_kr", "drgroot_official", "drgroot"]),
    ("케라시스", "KERASYS", ["kerasys_kr", "kerasys.official", "kerasys_official", "kerasys"]),
    ("루나", "LUNA", ["luna_cosmetic", "aekyung_luna", "luna_official", "luna_cosmetics"]),
    ("셀리맥스", "celimax", ["celimax_kr", "celimax.official", "celimax_global", "celimax_official", "celimax"]),
    ("아이소이", "isoi", ["isoi_official", "isoi.official"]),
    ("하루하루원더", "Haruharu WONDER", ["haruharuwonder_official", "haruharuwonder"]),
    ("클레어스", "Klairs", ["klairs_kr", "dearklairs_kr", "dearklairs", "klairs_official"]),
    ("퓨리토", "PURITO", ["purito_official", "purito_seoul"]),
    ("썸바이미", "SOME BY MI", ["somebymi_official", "somebymi"]),
    ("아임미미", "I'M MEME", ["imeme_kr", "immeme_official", "imeme_official", "i_m_meme"]),
    ("디어달리아", "Dear Dahlia", ["deardahlia_kr", "deardahliabeauty", "deardahlia", "deardahlia_official"]),
    ("컬러그램", "colorgram", ["colorgram_official", "colorgram.official"]),
    ("투에이엔", "2aN", ["2an_official", "2an.official"]),
    ("헉슬리", "HUXLEY", ["huxley_kr", "huxleyofficial", "huxley_official", "huxley.official"]),
    ("이즈앤트리", "Isntree", ["isntree_official", "isntree"]),
    ("파티온", "FATION", ["fation_official", "fation.official"]),
    ("원씽", "ONE THING", ["onething_official", "onething.official"]),
    ("리얼베리어", "Real Barrier", ["realbarrier_kr", "real_barrier", "realbarrier_official", "realbarrier"]),
    ("시드물", "SIDMOOL", ["sidmool_official", "sidmool"]),
    ("아로마티카", "AROMATICA", ["aromatica_kr", "aromatica.official", "aromatica_official", "aromatica"]),
    ("닥터올가", "Dr.ORGA", ["drorga.official", "dr.orga_official", "drorga_official", "dr.orga"]),
    ("센텔리안24", "CENTELLIAN24", ["centellian24_official", "centellian24"]),
    ("리더스", "LEADERS", ["leaders.official", "leaders_kr", "leaders_official", "leaders_cosmetics"]),
    ("파파레서피", "PAPA RECIPE", ["paparecipe_official", "paparecipe"]),
    ("바이오힐보", "BIOHEAL BOH", ["biohealboh", "bioheal_boh_official", "biohealboh_official", "bioheal_boh"]),
    ("브이티", "VT", ["vtcosmetics_official", "vtcosmetics", "vt_cosmetics"]),
    ("메디필", "MEDI-PEEL", ["medipeel_kr", "medipeel", "medipeel_official", "medi_peel"]),
    ("코스노리", "cosnori", ["cosnori_official", "cosnori"]),
    ("이지듀", "EASYDEW", ["easydew_official", "easydew"]),
    ("제로이드", "ZEROID", ["zeroid_official", "zeroid"]),
    ("아토팜", "ATOPALM", ["atopalm_official", "atopalm"]),
    ("비디비치", "VIDIVICI", ["vidivici_official", "vidivici.official"]),
    ("연작", "YUNJAC", ["yuunjak.official", "yeonjak_official", "yuunjak_official", "yuunjak", "yunjac_official"]),
    ("가히", "KAHI", ["kahi_official", "kahi.official", "kahi_korea"]),
    ("탬버린즈", "TAMBURINS", ["tamburins_kr", "tamburins.official", "tamburins", "tamburins_official"]),
    ("논픽션", "NONFICTION", ["nonfiction_official", "nonfiction.official"]),
    ("포맨트", "FORMENT", ["forment_official", "forment.official"]),
    ("아모스", "AMOS", ["amos_professional_kr", "amosprofessional_official", "amos_professional", "amosprofessional"]),
    ("닥터포헤어", "Dr.FORHAIR", ["dr.forhair", "drforhair_kr", "drforhair_official", "drforhair"]),
    ("다슈", "DASHU", ["dashu_official", "dashu.official"]),
    ("쿤달", "KUNDAL", ["kundal_kr", "kundal.official", "kundal_official", "kundal"]),
    ("어노브", "UNOVE", ["unove_kr", "unove_official_kr", "unove_official", "unove.official"]),
    ("비욘드", "BEYOND", ["beyond_korea", "beyond.official", "beyond_official", "beyond_kr"]),
    ("아이디얼포맨", "IDEAL FOR MEN", ["idealforman", "ideal_for_men_official", "idealforman_official", "ideal_for_men"]),
    ("그린핑거", "GREENFINGER", ["greenfinger_kr", "greenfinger.official", "greenfinger_official", "greenfinger.kr"]),
    ("궁중비책", "GOONGBE", ["goongbe_kr", "goongbe.official", "goongbe_official", "goongbe"]),
    ("스킨앤랩", "SKIN&LAB", ["skinnlab_official", "skinandlab"]),
    ("조성아", "JOSUNGAH", ["josungah_beauty", "josungah.official", "josungah22", "josungah_official"]),
    ("듀이트리", "DEWYTREE", ["dewytree_official", "dewytree"]),
    ("엔프라니", "enprani", ["enprani_kr", "enprani.official", "enprani_official", "enprani"]),
    ("모다모다", "MODAMODA", ["modamoda.kr", "modamoda_kr", "modamoda_official", "modamoda.official"]),
    ("아윤채", "AYUNCHE", ["ayunche_official", "ayunche"]),
    ("메이크온", "MAKEON", ["makeon_kr", "makeon", "makeon_official", "makeon.official"]),
    ("한스킨", "HANSKIN", ["hanskin_official", "hanskin"]),
    ("수려한", "SOORYEHAN", ["sooryehan_kr", "sooryehan.official", "sooryehan_official", "sooryehan"]),
    ("더샘", "the SAEM", ["thesaem_official", "thesaem_global", "thesaem"]),
    ("미팩토리", "MEFACTORY", ["mefactory_kr", "me_factory", "mefactory_official", "mefactory"]),
    ("나인위시스", "9wishes", ["9wishes_official", "9wishes_kr", "ninewishes_official", "9wishes"]),
    ("클라뷰", "CLAVUE", ["clavue.official", "clavue_kr", "clavue_official", "clavue"]),
    ("메디앤서", "MEDIANSWER", ["medianswer_official", "medi_answer"]),
    ("엘로엘", "eloel", ["eloel.official", "eloel_kr", "eloel_official", "eloel"]),
    ("오호라", "ohora", ["ohora_official", "ohora.official", "ohora_kr"]),
    ("데싱디바", "DASHING DIVA", ["dashingdiva.kr", "dashingdivakorea", "dashingdiva_kr", "dashingdiva_korea"]),
    ("멜릭서", "MELIXIR", ["melixir.official", "melixir_kr", "melixirskin", "melixir_official", "melixir"]),
    ("라곰", "LAGOM", ["lagom_kr", "lagom.official", "lagom_official", "lagomcellular"]),
    ("아떼", "athe", ["athe_official", "athe.official"]),
    ("필리밀리", "FILLIMILLI", ["fillimilli_official", "fillimilli"]),
    ("블랙루즈", "BLACK ROUGE", ["blackrouge_kr", "blackrougeofficial", "blackrouge_official", "blackrouge.official"]),
    ("닥터벨머", "Dr.Belmeur", ["drbelmeur.official", "dr.belmeur", "drbelmeur_official", "drbelmeur"]),
    ("유이크", "UIQ", ["uiq_official", "uiq.official"]),
    ("헤브블루", "HEVEBLUE", ["heveblue.official", "heveblue_kr", "heveblue_official", "heveblue"]),
    ("더랩바이블랑두", "THE LAB by blanc doux", ["thelabbyblancdoux", "thelab_official"]),
    ("하트퍼센트", "heart percent", ["heartpercent_official", "heartpercent"]),
    ("롱테이크", "LONGTAKE", ["longtake_official", "longtake.official"]),
    ("리엔", "RIEN", ["rien_kr", "rienhair", "rien_official", "rien_hair"]),
    ("댕기머리", "DAENGGIMEORI", ["daenggimeori.official", "daenggimeori_kr", "daenggimeori_official", "daenggimeori"]),
    ("엘라스틴", "ELASTINE", ["elastine.official", "elastine_korea", "elastine_official", "elastine_kr"]),
    ("온더바디", "ON THE BODY", ["onthebody.official", "onthebody_korea", "onthebody_official", "onthebody_kr"]),
    ("체이싱래빗", "CHASIN' RABBITS", ["chasinrabbits.official", "chasinrabbits.global", "chasingrabbits_official"]),
    ("아쿠아픽", "AQUAPICK", ["aquapick", "aquapick_official", "aquapick.official"]),
    ("올리브영", "OLIVE YOUNG", ["oliveyoung_official", "oliveyoung", "oliveyoung_global"]),
    ("오설록", "OSULLOC", ["osulloc_official", "osulloc"]),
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
    today = time.strftime("%Y-%m-%d")
    cutoff = time.strftime("%Y-%m-%d", time.localtime(time.time() - RETRY_DAYS * 86400))
    misses = json.loads(MISSES.read_text(encoding="utf-8")) if MISSES.exists() else {}
    misses = {h: d for h, d in misses.items() if d >= cutoff}
    out, calls, waiting, limited = [], 0, 0, False
    # Already verified brands first, so a short budget never drops a known account.
    for brand, en, guesses in sorted(CANDIDATES, key=lambda c: c[0] not in old):
        prev = old.get(brand)
        tries = ([prev["handle"]] if prev else []) + [g for g in guesses if (not prev or g != prev["handle"]) and g not in misses]
        found = None
        if limited or (calls + (1 if prev else len(tries)) > MAX_CALLS and tries):
            if prev:
                out.append(prev)  # keep the last good entry
            waiting += 1
            continue
        for h in tries:
            calls += 1
            try:
                acc = discover(token, ig_user, h)
            except urllib.error.HTTPError as e:
                try:
                    err = json.loads(e.read().decode("utf-8")).get("error", {})
                except Exception:
                    err = {}
                if err.get("code") in (4, 17, 32, 613):  # rate limited: stop, try the rest next run
                    print(f"Rate limited at @{h}: {err.get('message')}")
                    limited = True
                    break
                if e.code != 400:
                    print(f"@{h}: HTTP {e.code}")
                acc = None
            except Exception as e:
                print(f"@{h}: {e}")
                continue
            time.sleep(0.4)
            if acc and (acc.get("followers_count") or 0) >= MIN_FOLLOWERS:
                found = acc
                break
            if not prev or h != prev["handle"]:
                misses[h] = today
        if found:
            out.append({"brand": brand, "en": en, "handle": found["username"], "name": found.get("name"),
                        "followers": found.get("followers_count"), "picture": found.get("profile_picture_url")})
            print(f"{brand}: @{found['username']} ({found.get('followers_count')})")
        elif prev:
            out.append(prev)  # one bad call shouldn't drop a verified brand
            print(f"{brand}: kept @{prev['handle']} (check failed)")
        else:
            print(f"{brand}: not found ({', '.join(tries) or 'all guesses tried recently'})")
    out.sort(key=lambda r: -(r.get("followers") or 0))
    OUT.write_text(json.dumps({"brands": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    MISSES.write_text(json.dumps(misses, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    print(f"{len(out)}/{len(CANDIDATES)} brands verified, {calls} API calls, {waiting} brands waiting for the next run")


if __name__ == "__main__":
    main()
