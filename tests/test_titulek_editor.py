# Editor stylů titulků (familiar/titulek_editor.py): seznam, úpravy a náhled, ukládání stylů
# a configu, přepisy běžících oken, neuložené změny, `familiar titulky`.
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from familiar import cli, config, paths, titulek
from familiar import titulek_editor as te

B = QMessageBox.StandardButton


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def home(tmp_path, monkeypatch, app):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    (tmp_path / "run").mkdir()
    (tmp_path / "proc").mkdir()
    monkeypatch.setattr(te, "PROC", str(tmp_path / "proc"))
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: B.Yes)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: B.Ok)
    titulek.vycisti_cache()
    return tmp_path


def otevrit(styl=None):
    e = te.EditorTitulku(styl=styl)
    e.show()
    QApplication.processEvents()
    return e


def jmeno(e, monkeypatch, sid, nazev="Můj"):
    monkeypatch.setattr(e, "_zeptej_jmeno", lambda *a, **k: (sid, nazev))


def soubor(sid):
    return os.path.join(titulek.styly_dir(), sid + ".toml")


def ids(e):
    return [e.seznam.item(i).data(0x0100) for i in range(e.seznam.count()) if e.seznam.item(i).data(0x0100)]


def test_seznam_predvoleb_a_vlastnich(home):
    titulek.uloz_styl({**titulek.STYL_VYCHOZI, "id": "muj", "nazev": "Můj"})
    e = otevrit()
    assert ids(e) == list(titulek.PREDVOLBY) + ["muj"]
    assert e.sid == "nativni" and e.je_predvolba() and not e.ma_zmeny()
    assert "*" not in e.windowTitle() and "Nativní" in e.windowTitle()
    assert not e.b_smazat.isEnabled() and not e.b_ulozit.isEnabled()
    assert e.vyber("muj") and e.styl["nazev"] == "Můj" and e.b_smazat.isEnabled() and e.b_prejm.isEnabled()
    e.close()


def test_neznamy_styl_z_prikazove_radky(home):
    e = otevrit("neexistuje")
    assert e.sid == "nativni" and "neexistuje" in e.stav.text()
    e.close()


def test_duplikace_predvolby(home, monkeypatch):
    e = otevrit("plamen")
    jmeno(e, monkeypatch, "moje-plamen", "Můj plamen")
    assert e.duplikovat()
    assert os.path.isfile(soubor("moje-plamen")) and e.sid == "moje-plamen" and not e.je_predvolba()
    s = titulek.nacti_styl("moje-plamen")
    assert s["nazev"] == "Můj plamen" and s["vypln"]["druh"] == "plamen"
    assert s["reakce"] == titulek.PREDVOLBY["plamen"]["reakce"]
    assert "moje-plamen" in ids(e) and not e.ma_zmeny()
    e.close()


def test_uprava_meni_nahled_a_titulek(home):
    e = otevrit("nativni")
    e.c_motiv.setCurrentIndex(e.c_motiv.findData("tmavy"))
    pred = e.nahled.snimek()
    w = e.panel.pole["pismo.velikost"].w
    w.setValue(20)                                   # jako uživatel: signál z widgetu
    assert e.styl["pismo"]["velikost"] == 20.0 and e.zmeny_stylu()
    assert e.windowTitle().endswith("*") and e.b_ulozit.isEnabled()
    e.panel.pole["vypln.druh"].w.setCurrentIndex(titulek.DRUHY_VYPLNE.index("prechod"))
    barvy = e.panel.pole["vypln.barvy"]
    barvy.pridat()
    barvy._uprav(1, "#ff000080")
    assert e.styl["vypln"]["druh"] == "prechod" and e.styl["vypln"]["barvy"] == ["lista", "#ff000080"]
    assert e.nahled.kresba.vypln == "prechod"
    assert e.nahled.snimek() != pred
    # ostatní klíče zůstaly přesně (spinbox nezaokrouhlil, co uživatel neměnil)
    assert e.styl["zare"] == titulek.PREDVOLBY["nativni"]["zare"]
    e.close()


def test_validace_ukaze_chybu(home):
    e = otevrit("nativni")
    e.styl["pismo"]["velikost"] = 500           # jako z rozbitého importu (widget by to nedovolil)
    e.styl["vypln"]["barvy"] = ["modra"]
    e._po_zmene()
    assert "pismo.velikost" in e.stav.text() and "vypln.barvy" in e.stav.text()
    assert e.panel.pole["pismo.velikost"].styleSheet() and not e.panel.pole["pismo.tucne"].styleSheet()
    assert e.nahled.kresba.velikost_pt == 0          # náhled kreslí validovaný styl
    e.styl["pismo"]["velikost"] = 0.0
    e.styl["vypln"]["barvy"] = ["lista"]
    e._po_zmene()
    assert not e.panel.pole["pismo.velikost"].styleSheet() and "Chyba" not in e.stav.text()
    e.close()


def test_ulozeni_predvolby_se_zepta_na_id_a_smazani(home, monkeypatch):
    e = otevrit("neon")
    e.panel.pole["animace.rychlost"].w.setValue(2.5)
    otazky = []
    monkeypatch.setattr(e, "_zeptej_jmeno", lambda *a, **k: otazky.append(a) or ("modry", "Modrý neon"))
    assert e.ulozit_styl()
    assert otazky and e.sid == "modry" and not e.ma_zmeny()
    s = titulek.nacti_styl("modry")
    assert s["animace"]["rychlost"] == 2.5 and s["nazev"] == "Modrý neon"
    assert titulek.nacti_styl("neon") == titulek.PREDVOLBY["neon"]       # předvolba beze změny
    # další úprava už se jen uloží (bez otázky)
    e.panel.pole["animace.rychlost"].w.setValue(3.0)
    assert e.ulozit_styl() and len(otazky) == 1 and titulek.nacti_styl("modry")["animace"]["rychlost"] == 3.0
    assert e.smazat()
    assert not os.path.exists(soubor("modry")) and "modry" not in ids(e) and e.sid == "nativni"
    e.close()


def test_vlastni_verze_predvolby(home, monkeypatch):
    e = otevrit("plamen")
    e.panel.pole["pismo.kurziva"].w.setChecked(True)
    jmeno(e, monkeypatch, "plamen", "Plamen")
    assert e.ulozit_styl()                      # stejné id = tvoje verze předvolby (potvrzeno Yes)
    assert os.path.isfile(soubor("plamen")) and e.sid == "plamen" and not e.je_predvolba()
    assert "tvoje verze" in e.seznam.currentItem().text()
    assert e.smazat()
    assert e.sid == "plamen" and e.je_predvolba() and not e.styl["pismo"]["kurziva"]
    e.close()


def test_reakce_na_stav(home):
    e = otevrit("nativni")
    radek = e.klice_r.index(("stav", "waiting"))     # nativní práce má dýchání; čekání jen tečku
    e.tab_r.setCurrentCell(radek, 0)
    assert e.reakce == ("stav", "waiting") and e.c_stav.currentData() == "waiting"
    p = e.panel_r
    assert not p.pole["animace.druh"].isEnabled()
    p.zapnute["animace.druh"].setChecked(True)
    assert p.pole["animace.druh"].isEnabled()
    p.pole["animace.druh"].w.setCurrentIndex(titulek.DRUHY_ANIMACE.index("vlna"))
    assert e.styl["reakce"]["waiting"]["animace"] == {"druh": "vlna"} and e.styl["reakce"]["waiting"]["ikona"] == "!"
    assert e.nahled.kresba.animace == "vlna" and "animace" in e.tab_r.item(radek, 1).text()
    e.c_stav.setCurrentIndex(e.c_stav.findData("idle"))
    assert e.nahled.kresba.animace == "zadna"
    # nálada
    radek = e.klice_r.index(("nalada", "radost"))
    e.tab_r.setCurrentCell(radek, 0)
    p.zapnute["pismo.tucne"].setChecked(True)
    p.pole["pismo.tucne"].w.setChecked(True)
    assert e.styl["reakce"]["nalada"] == {"radost": {"pismo": {"tucne": True}}}
    assert e.c_nalada.currentData() == "radost" and e.nahled.kresba.tucne
    e.zrusit_reakci()
    assert "nalada" not in e.styl["reakce"] and not e.nahled.kresba.tucne
    _, chyby = titulek.validuj_styl(e.styl)
    assert chyby == []
    e.close()


def test_sablona_do_configu(home):
    path = paths.config_file()
    os.makedirs(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as f:
        f.write("# můj komentář\nverze = 1\n\n[titulek]\nstyl = \"neon\"   # tady\n")
    e = otevrit()
    assert e.sid == "neon" and e.e_sablona.text() == titulek.SABLONA
    e.e_sablona.setText("{repo} · {vetev} {preklep}")
    e.e_sablona.textEdited.emit(e.e_sablona.text())
    assert e.zmeny_configu() == {"titulek.sablona": "{repo} · {vetev} {preklep}"} and e.windowTitle().endswith("*")
    assert "preklep" in e.l_varovani.text()
    assert e.nahled.text == "familiar · main {preklep}"
    e.c_repo.setCurrentIndex(e.c_repo.findData("remote"))
    assert e.ulozit_text()
    text = open(path, encoding="utf-8").read()
    assert "# můj komentář" in text and "# tady" in text
    cfg = config.load(path)["titulek"]
    assert cfg["sablona"] == "{repo} · {vetev} {preklep}" and cfg["repo_jmeno"] == "remote" and cfg["styl"] == "neon"
    assert not e.ma_zmeny() and not e.b_text_ulozit.isEnabled()
    e.close()


def test_pouzit_nastavi_styl_a_zapne(home, monkeypatch):
    e = otevrit("glitch")
    assert e.pouzit()
    cfg = config.load()["titulek"]
    assert cfg["styl"] == "glitch" and cfg["zapnuto"] is True
    # neuložený styl se nejdřív uloží (předvolba pod novým id)
    e.panel.pole["obrys.sirka"].w.setValue(2.0)
    jmeno(e, monkeypatch, "muj-glitch")
    assert e.pouzit() and config.load()["titulek"]["styl"] == "muj-glitch"
    assert "✓" in e.seznam.currentItem().text() and "v configu" in e.seznam.currentItem().toolTip()
    e.close()


def falesny_claude(home, pid, cwd, comm="claude"):
    d = home / "proc" / str(pid)
    d.mkdir()
    (d / "comm").write_text(comm + "\n")
    os.symlink(cwd, d / "cwd")


def test_bezici_okna_a_prepisy(home):
    repo = home / "projekty" / "anteny"
    (repo / ".git").mkdir(parents=True)
    (repo / ".git" / "HEAD").write_text("ref: refs/heads/f3.8\n")
    (repo / "sim").mkdir()
    falesny_claude(home, 4242, repo / "sim")
    falesny_claude(home, 4343, home, comm="bash")
    assert [s["pid"] for s in te.zive_session()] == [4242]
    e = otevrit("nativni")
    e.tabs.setCurrentIndex(3)
    assert e.strom.topLevelItemCount() == 1 and e.okno()["pid"] == 4242 and e.okno()["jmeno"] == "sim"
    e.r_text.setChecked(True)
    e.e_o_text.setText("Anténa F3.8")
    e.c_o_styl.setCurrentIndex(e.c_o_styl.findData("plamen"))
    assert e.pouzit_na_okno()
    assert titulek.Prepisy().nacti() == {"4242": {"text": "Anténa F3.8", "styl": "plamen"}}
    assert "Anténa" in e.strom.topLevelItem(0).text(3)
    e.kontext_z_okna(4242)
    pole = e.kontext_pole()
    assert (pole["repo"], pole["slozka"], pole["podslozka"], pole["vetev"]) == ("anteny", "sim", "sim", "f3.8")
    assert e.nahled.text == "Anténa F3.8"            # pevný text okna, bez ikony v klidu
    e.r_sablona.setChecked(True)
    e.e_o_sablona.setText("{repo}@{vetev}")
    e.c_o_styl.setCurrentIndex(0)
    assert e.pouzit_na_okno() and titulek.Prepisy().nacti() == {"4242": {"sablona": "{repo}@{vetev}"}}
    assert e.nahled.text == "anteny@f3.8"
    assert e.okno_zpet() and titulek.Prepisy().nacti() == {}
    assert e.nahled.text == "anteny › sim · Titulky oken"
    e.close()


def test_neulozene_zmeny(home, monkeypatch):
    e = otevrit("duha")
    e.panel.pole["pismo.tucne"].w.setChecked(True)      # duha má tučné jen přes váhu; změna = přepnutí
    assert e.ma_zmeny()
    odpoved = [B.Cancel]
    monkeypatch.setattr(e, "_zeptej_ulozit", lambda text: odpoved[0])
    assert not e.vyber("zlato") and e.sid == "duha"          # Zrušit: zůstane
    assert not e.close() and e.isVisible()
    odpoved[0] = B.Discard
    assert e.vyber("zlato") and e.sid == "zlato" and not e.ma_zmeny()
    e.e_sablona.setText("{slozka}")
    e.e_sablona.textEdited.emit("{slozka}")
    assert e.ma_zmeny() and e.close() and not e.isVisible()
    assert config.load()["titulek"]["sablona"] == titulek.SABLONA        # zahozeno
    e = otevrit("duha")
    e.panel.pole["pismo.tucne"].w.setChecked(True)
    monkeypatch.setattr(e, "_zeptej_ulozit", lambda text: B.Save)
    jmeno(e, monkeypatch, "tenka-duha")
    assert e.close() and titulek.nacti_styl("tenka-duha")["pismo"]["tucne"]
    e.close()


def test_import_export(home, monkeypatch):
    e = otevrit("led")
    cesta = str(home / "led.toml")
    assert e.exportovat(cesta)
    with open(cesta, "a", encoding="utf-8") as f:
        f.write("\n[navic]\nx = 1\n")
    jmeno(e, monkeypatch, "muj-led", "Můj LED")
    assert e.importovat(cesta)
    assert e.sid == "muj-led" and titulek.nacti_styl("muj-led")["animace"] == titulek.PREDVOLBY["led"]["animace"]
    e.close()


def test_prejmenovat_prepise_config_i_okna(home, monkeypatch):
    titulek.uloz_styl({**titulek.STYL_VYCHOZI, "id": "stary", "nazev": "Starý"})
    falesny_claude(home, 77, home)
    titulek.Prepisy().nastav(77, styl="stary")
    e = otevrit("stary")
    assert e.pouzit()
    jmeno(e, monkeypatch, "novy", "Nový")
    assert e.prejmenovat()
    assert not os.path.exists(soubor("stary")) and os.path.isfile(soubor("novy")) and e.sid == "novy"
    assert config.load()["titulek"]["styl"] == "novy" and titulek.Prepisy().nacti() == {"77": {"styl": "novy"}}
    e.close()


def test_animace_pauza_krok(home):
    e = otevrit("plamen")
    assert e.timer.isActive() and e.nahled.kresba.animuje
    e.prepni_pauzu()
    t = e.t
    e._tik()
    assert e.t == t
    e.krok()
    assert e.t > t and e.nahled.t == e.t
    e.c_rychlost.setCurrentIndex(te.RYCHLOSTI.index(4.0))
    t = e.t
    e.krok()
    assert abs(e.t - t - 4 * te.SNIMEK_MS / 1000) < 1e-9
    e.ch_aktivni.setChecked(False)
    e.s_vyska.setValue(40)
    assert not e.nahled.aktivni and e.nahled.snimek().height() == 46
    e.hide()
    assert not e.timer.isActive()
    e.close()


def test_otevri_a_cli(home):
    args = cli.parser().parse_args(["titulky", "--styl", "neon"])
    assert args.func is cli.cmd_titulky and args.styl == "neon"
    w = te.otevri(styl="neon")
    assert w.isVisible() and w.sid == "neon"
    assert te.otevri(styl="pixel") is w and w.sid == "pixel"
    w.close()
    QApplication.sendPostedEvents(None, 0)      # WA_DeleteOnClose → deleteLater
    from PySide6.QtCore import QEvent
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    QApplication.processEvents()
    assert te._okno is None


# --- nové klíče stylu: váha, členění, indikátor, akcent a prázdná barva ----------------------

def vyber_data(w, v):
    """Volba z nabídky jako uživatel: nastavení položky a signál activated."""
    i = w.findData(v)
    w.setCurrentIndex(i)
    w.activated.emit(i)


def test_vaha_nabidka_a_vlastni_hodnota(home):
    e = otevrit("nativni")
    p = e.panel.pole["pismo.vaha"]
    assert p.w.itemData(0) == 0 and [p.w.itemData(i) for i in range(p.w.count())] == [0, 300, 400, 500, 600, 700, 800]
    vyber_data(p.w, 700)
    assert e.styl["pismo"]["vaha"] == 700 and isinstance(e.styl["pismo"]["vaha"], int)
    assert not e.panel.pole["pismo.tucne"].isEnabled()          # váha > 0 tučné přebije
    vyber_data(p.w, 0)
    assert e.styl["pismo"]["vaha"] == 0 and e.panel.pole["pismo.tucne"].isEnabled()
    p.w.lineEdit().setText("650")                               # ručně napsané číslo (ne z nabídky)
    p.w.lineEdit().textEdited.emit("650")
    assert e.styl["pismo"]["vaha"] == 650 and p.hodnota() == 650
    p.w.lineEdit().setText("12x")                               # rozepsané / neplatné drží poslední hodnotu
    p.w.lineEdit().textEdited.emit("12x")
    assert e.styl["pismo"]["vaha"] == 650
    e.close()


def test_cleneni_sednuti_a_hodnoty(home):
    e = otevrit("nativni")
    assert e.panel.pole["cleneni.zapnuto"].hodnota() is True       # nativní má členění zapnuté
    cb = e.panel.pole["cleneni.zapnuto"].w
    cb.setChecked(False)
    for c in ("cleneni.hlavni_vaha", "cleneni.hlavni_barva", "cleneni.vedlejsi_pruhlednost",
              "cleneni.oddelovac_pruhlednost"):
        assert not e.panel.pole[c].isEnabled(), c               # bez členění nic nedělají
    cb.setChecked(True)
    assert e.panel.pole["cleneni.hlavni_vaha"].isEnabled() and e.styl["cleneni"]["zapnuto"] is True
    e.panel.pole["cleneni.oddelovac_pruhlednost"].w.setValue(0.25)
    assert e.styl["cleneni"]["oddelovac_pruhlednost"] == 0.25
    vyber_data(e.panel.pole["cleneni.hlavni_vaha"].w, 800)
    assert e.styl["cleneni"]["hlavni_vaha"] == 800
    # prázdná hlavni_barva = výplň stylu; jde zvolit i vrátit
    barva = e.panel.pole["cleneni.hlavni_barva"]
    assert barva.prazdna and barva.hodnota() == ""
    barva._dej("akcent")
    assert e.styl["cleneni"]["hlavni_barva"] == "akcent"
    barva._dej("")
    assert e.styl["cleneni"]["hlavni_barva"] == "" and titulek.validuj_styl(e.styl)[1] == []
    e.close()


def test_indikator_sednuti_a_barvy(home):
    e = otevrit("nativni")
    druh = e.panel.pole["indikator.druh"]
    assert [druh.w.itemData(i) for i in range(druh.w.count())] == list(titulek.DRUHY_INDIKATORU)
    vyber_data(druh.w, "zadny")
    assert not e.panel.pole["indikator.barva"].isEnabled() and not e.panel.pole["indikator.strana"].isEnabled()
    vyber_data(druh.w, "krouzek")
    assert e.panel.pole["indikator.barva"].isEnabled() and not e.panel.pole["indikator.pulz"].isEnabled()
    vyber_data(druh.w, "tecka")
    assert e.panel.pole["indikator.pulz"].isEnabled()
    e.panel.pole["indikator.pulz"].w.setChecked(True)
    vyber_data(e.panel.pole["indikator.strana"].w, "vpravo")
    assert e.styl["indikator"] == {"druh": "tecka", "barva": "lista", "pulz": True, "strana": "vpravo"}
    b = e.panel.pole["indikator.barva"]
    b._dej("")                                                  # prázdná = barva textu
    assert e.styl["indikator"]["barva"] == ""
    b._dej("akcent")
    assert e.styl["indikator"]["barva"] == "akcent"
    e.close()


def test_klicova_slova_barev_v_nabidkach(home, monkeypatch):
    e = otevrit("nativni")
    p = e.panel.pole["obrys.barva"]
    assert not p.prazdna                                        # obrys nemá prázdnou barvu
    texty = [a.text() for a in p.b.menu().actions()]
    assert any("akcent" in t for t in texty) and any("lista" in t or "lišty" in t for t in texty)
    assert not any("prázdná" in t for t in texty)
    monkeypatch.setattr(te.QInputDialog, "getText", lambda *a, **k: ("  AKCENT ", True))
    p.zadat()
    assert e.styl["obrys"]["barva"] == "akcent"
    monkeypatch.setattr(te.QInputDialog, "getText", lambda *a, **k: ("", True))
    p.zadat()                                                   # prázdné zadání u neprázdné barvy se nebere
    assert e.styl["obrys"]["barva"] == "akcent"
    monkeypatch.setattr(te.QInputDialog, "getText", lambda *a, **k: ("", True))
    e.panel.pole["indikator.druh"].w.setCurrentIndex(0)
    e.panel.pole["indikator.barva"].zadat()                     # prázdná povolená → bere se
    assert e.styl["indikator"]["barva"] == ""
    assert not te._vzorek("").isNull() and not te._vzorek("akcent").isNull()
    e.close()


def test_predvolba_sklo_a_animace_tok(home):
    e = otevrit("sklo")
    assert e.styl["pozadi"]["druh"] == "sklo" and e.panel.pole["pozadi.druh"].hodnota() == "sklo"
    assert [e.panel.pole["animace.druh"].w.itemData(i) for i in range(e.panel.pole["animace.druh"].w.count())] \
        == list(titulek.DRUHY_ANIMACE)
    vyber_data(e.panel.pole["animace.druh"].w, "tok")
    assert e.styl["animace"]["druh"] == "tok" and e.nahled.kresba.animace == "tok"
    assert e.panel.pole["animace.druh"].w.itemText(e.panel.pole["animace.druh"].w.findData("prosvit")) \
        == "prosvit (pruh světla)"
    e.close()


def test_nahled_bez_ikony_pri_indikatoru(home):
    e = otevrit("nativni")
    e.panel.pole["ikona"]._dej("★")                          # jako uživatel: pole ikony v panelu
    assert e.styl["ikona"] == "★" and e.efektivni()["indikator"]["druh"] == "tecka"
    _, k = e.text_nahledu()
    assert k.ikona == ""                                        # vektorový indikátor místo znaku
    snimek = e.nahled.snimek()
    vyber_data(e.panel.pole["indikator.druh"].w, "zadny")
    _, k = e.text_nahledu()
    assert k.ikona == "★" and e.nahled.snimek() != snimek       # bez indikátoru se znak ukáže
    e.close()


def test_reakce_s_indikatorem_a_nalada(home):
    e = otevrit("nativni")
    e.tab_r.setCurrentCell(e.klice_r.index(("stav", "error")), 0)
    p = e.panel_r
    p.zapnute["indikator.druh"].setChecked(True)
    vyber_data(p.pole["indikator.druh"].w, "krizek")
    p.zapnute["indikator.barva"].setChecked(True)
    p.pole["indikator.barva"]._dej("#ff5d5d")
    assert e.styl["reakce"]["error"]["indikator"] == {"druh": "krizek", "barva": "#ff5d5d"}
    assert e.nahled.kresba.indikator == "krizek"
    assert "indikátor" in e.tab_r.item(e.klice_r.index(("stav", "error")), 1).text()
    e.c_stav.setCurrentIndex(e.c_stav.findData("idle"))
    assert e.nahled.kresba.indikator == "tecka"
    e.tab_r.setCurrentCell(e.klice_r.index(("nalada", "frustrace")), 0)
    p.zapnute["indikator.druh"].setChecked(True)
    vyber_data(p.pole["indikator.druh"].w, "vykricnik")
    assert e.styl["reakce"]["nalada"]["frustrace"]["indikator"] == {"druh": "vykricnik"}
    assert e.nahled.kresba.indikator == "vykricnik"
    e.zrusit_reakci()
    assert "nalada" not in e.styl["reakce"] and e.styl["reakce"]["error"]["indikator"]["druh"] == "krizek"
    _, chyby = titulek.validuj_styl(e.styl)
    assert chyby == []
    e.close()


def test_novy_vycet_v_nabidkach(home):
    e = otevrit("nativni")
    for cesta, pole in (("indikator.druh", e.panel.pole["indikator.druh"]),
                        ("indikator.strana", e.panel.pole["indikator.strana"]),
                        ("pozadi.druh", e.panel.pole["pozadi.druh"]), ("animace.druh", e.panel.pole["animace.druh"]),
                        ("zare.druh", e.panel.pole["zare.druh"]), ("vypln.druh", e.panel.pole["vypln.druh"])):
        assert [pole.w.itemData(i) for i in range(pole.w.count())] == list(titulek.VYCTY[cesta]), cesta
        for v in titulek.VYCTY[cesta]:                          # každá hodnota má popisek
            assert pole.w.itemText(pole.w.findData(v))
    assert e.panel.pole["indikator.druh"].w.itemText(e.panel.pole["indikator.druh"].w.findData("krouzek")) == "kroužek"
    assert e.panel.pole["pozadi.druh"].w.itemText(e.panel.pole["pozadi.druh"].w.findData("sklo")) == "matné sklo"
    e.close()


def test_rozvrh_podle_sirky_bez_preteceni(home):
    e = otevrit("nativni")
    p = e.panel
    assert p.sloupcu_pro(200) == 1 and p.sloupcu_pro(4000) == max(p.rozvrh)
    pr = e.panel_r
    assert pr.sloupcu_pro(10) == 1
    # každý sloupec se vejde do vypočtené šířky: součet nejširších skupin ≤ šířka
    for n in sorted(p.rozvrh):
        if n == 1:
            continue
        s = sum(max(p.skupiny[t].minimumSizeHint().width() for t in sl) for sl in p.rozvrh[n])
        assert p.sloupcu_pro(s + 24 * (n - 1)) >= n
    e.close()


def otevrene(p):
    return {t for t, box in p.skupiny.items() if box.otevrena}


def prepsane(cast):
    return {t for t in titulek.TABULKY if t in cast} | ({"ikona"} if "ikona" in cast else set())


def test_reakce_sbalitelne_skupiny(home):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    e = otevrit("glitch")
    e.tabs.setCurrentIndex(1)
    p = e.panel_r
    assert not any(box.sbalitelna for box in e.panel.skupiny.values())     # záložka Styl se nesbaluje
    radek = e.klice_r.index(("stav", "working"))
    e.tab_r.setCurrentCell(radek, 0)
    QApplication.processEvents()
    cast = titulek.PREDVOLBY["glitch"]["reakce"]["working"]
    assert otevrene(p) == prepsane(cast) and "vypln" not in otevrene(p)
    assert not p.skupiny["vypln"].obsah.isVisible() and p.skupiny["animace"].obsah.isVisible()
    assert p.skupiny["animace"].title() == f"▾ Animace ({len(cast['animace'])})"
    assert p.skupiny["vypln"].title() == "▸ Výplň"
    vyska = p.skupiny["vypln"].height()
    assert vyska < p.skupiny["ikona"].height()                  # sbalená = jen řádek nadpisu
    QTest.mouseClick(p.skupiny["vypln"], Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(20, 5))
    QApplication.processEvents()
    assert p.skupiny["vypln"].otevrena and p.skupiny["vypln"].obsah.isVisible()
    assert p.skupiny["vypln"].height() > vyska
    # ovládací prvky v rozbalené skupině dál mění styl, nadpis ukáže počet
    p.zapnute["vypln.druh"].setChecked(True)
    vyber_data(p.pole["vypln.druh"].w, "duha")
    assert e.styl["reakce"]["working"]["vypln"] == {"druh": "duha"}
    assert e.nahled.kresba.vypln == "duha" and "výplň" in e.tab_r.item(radek, 1).text()
    assert p.skupiny["vypln"].title() == "▾ Výplň (1)"
    # klik do rozbalené skupiny pod nadpisem ji nesbalí, klik na nadpis ano
    box = p.skupiny["obrys"]
    QTest.mouseClick(box, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(20, 5))
    QApplication.processEvents()
    assert box.otevrena and box.height() > vyska
    QTest.mouseClick(box, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(box.width() - 3, box.height() - 3))
    assert box.otevrena
    QTest.mouseClick(box, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(20, 5))
    assert not box.otevrena
    # znovu načtená táž reakce (uložení, zahození…) nechá rozbalené rozbalené; jiná reakce jen své skupiny
    e.vyber_reakci(radek)
    assert {"vypln"} | prepsane(cast) <= otevrene(p)
    jina = e.klice_r.index(("stav", "idle"))
    e.tab_r.setCurrentCell(jina, 0)
    assert otevrene(p) == prepsane(titulek.PREDVOLBY["glitch"]["reakce"].get("idle", {}))
    e.b_r_vse.setChecked(True)
    assert otevrene(p) == set(p.skupiny)
    e.tab_r.setCurrentCell(radek, 0)
    assert otevrene(p) == set(p.skupiny)                        # „rozbalit vše“ platí i pro další reakce
    e.b_r_vse.setChecked(False)
    assert otevrene(p) == prepsane(e.styl["reakce"]["working"])
    # Zrušit reakci: reakce nic nepřepisuje, rozbalené skupiny zůstanou (pohled neuskočí), počty zmizí
    e.zrusit_reakci()
    assert "working" not in e.styl["reakce"] and e.tab_r.item(radek, 1).text() == "–"
    assert otevrene(p) == prepsane(cast) | {"vypln"}
    assert all("(" not in box.title() for box in p.skupiny.values())
    assert e.nahled.kresba.vypln == "barva"
    _, chyby = titulek.validuj_styl(e.styl)
    assert chyby == []
    e.close()


@pytest.mark.parametrize("velikost", [(1000, 700), (1180, 800), (1500, 900)])
def test_reakce_v_uzkem_okne_bez_preteceni(home, velikost):
    e = otevrit("glitch")
    e.tabs.setCurrentIndex(1)
    e.tab_r.setCurrentCell(e.klice_r.index(("stav", "working")), 0)
    e.resize(*velikost)
    for _ in range(3):
        QApplication.processEvents()
    assert (e.width(), e.height()) == velikost
    a, p = e.oblast_r, e.panel_r
    lo, hi = te.TABULKA_REAKCI
    assert lo <= e.tab_r.width() <= hi
    for vse in (False, True):                   # i když se rozbalí všechny skupiny
        e.b_r_vse.setChecked(vse)
        for _ in range(3):
            QApplication.processEvents()
        assert a.horizontalScrollBar().maximum() == 0, vse                  # žádný vodorovný posuvník
        assert a.widget().minimumSizeHint().width() <= a.viewport().width(), vse
        for box in p.skupiny.values():          # nic oříznuté ani zmáčknuté pod minimum
            if box.otevrena:
                assert box.width() >= box.minimumSizeHint().width(), box.tab
    e.b_r_vse.setChecked(False)
    for _ in range(3):
        QApplication.processEvents()
    # sbalené nepřepsané skupiny: panel nepřesáhne o moc výšku oblasti (dřív v 1000×700 přes trojnásobek)
    assert a.widget().height() <= 1.5 * a.viewport().height()
    if velikost[0] >= 1180:                     # od výchozí velikosti dva sloupce (tabulka zúžená)
        assert p.sloupcu >= 2
    if velikost == (1000, 700):                 # nejmenší okno: tabulka v plné šířce, panel v jednom sloupci
        assert e.tab_r.width() == hi and p.sloupcu == 1
    e.close()


def test_kolo_ulozeni_nacteni_a_import(home, monkeypatch):
    e = otevrit("nativni")
    e.panel.pole["pismo.vaha"].w.lineEdit().setText("650")
    e.panel.pole["pismo.vaha"].w.lineEdit().textEdited.emit("650")
    e.panel.pole["cleneni.zapnuto"].w.setChecked(True)
    e.panel.pole["cleneni.hlavni_barva"]._dej("akcent")
    vyber_data(e.panel.pole["indikator.druh"].w, "mesic")
    e.panel.pole["indikator.barva"]._dej("#2fd27c")
    vyber_data(e.panel.pole["indikator.strana"].w, "vpravo")
    vyber_data(e.panel.pole["animace.druh"].w, "dech")
    vyber_data(e.panel.pole["pozadi.druh"].w, "sklo")
    e.tab_r.setCurrentCell(e.klice_r.index(("stav", "waiting")), 0)
    e.panel_r.zapnute["indikator.druh"].setChecked(True)
    vyber_data(e.panel_r.pole["indikator.druh"].w, "fajfka")
    jmeno(e, monkeypatch, "kolo", "Kolo")
    assert e.duplikovat()
    ulozeny = titulek.nacti_styl("kolo")
    assert ulozeny["pismo"]["vaha"] == 650 and ulozeny["cleneni"]["hlavni_barva"] == "akcent"
    assert ulozeny["indikator"] == {"druh": "mesic", "barva": "#2fd27c", "pulz": False, "strana": "vpravo"}
    # předvolba nativni už ve stavu čekání má barvu a pulz; přepsaný je jen druh
    assert ulozeny["reakce"]["waiting"]["indikator"] == {"druh": "fajfka", "barva": "#f5a524", "pulz": True}
    assert ulozeny["animace"]["druh"] == "dech" and ulozeny["pozadi"]["druh"] == "sklo"
    e.close()
    # načíst → uložit → načíst dá stejný styl
    e2 = otevrit("kolo")
    assert e2.styl == ulozeny
    assert e2.ulozit_styl() and titulek.nacti_styl("kolo") == ulozeny
    # export → import (jiné id) dá stejný styl
    cesta = str(home / "kolo.toml")
    assert e2.exportovat(cesta)
    jmeno(e2, monkeypatch, "kolo-z-importu", "Z importu")
    assert e2.importovat(cesta)
    assert titulek.nacti_styl("kolo-z-importu") == {**ulozeny, "id": "kolo-z-importu", "nazev": "Z importu"}
    e2.close()


def test_predvolby_se_neupravuji_pri_zobrazeni(home):
    e = otevrit("nativni")
    for sid in titulek.PREDVOLBY:
        e.vyber(sid, ptat=False)
    assert titulek.nacti_styl("nativni") == titulek.PREDVOLBY["nativni"]
    assert not os.path.exists(soubor("nativni"))
    e.close()
