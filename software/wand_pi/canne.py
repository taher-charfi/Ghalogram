"""
Ghalogram - programme de la canne (Raspberry Pi).

La canne s'annonce en Bluetooth (GH-W-<numéro>) ; l'application du téléphone s'y connecte, lit sa fiche (INFO),
envoie la séance, le GPS et les commandes. La canne compte les oranges en marchant (caméra + modèle + suivi),
les répartit par arbre grâce aux clics du bouton sur les troncs, tire les arrêts, mesure le balayage de près,
et envoie tout au téléphone (contrat de données §4, §5, §10).

Bouton (ou clavier : Entrée = appui court, l + Entrée = appui long) :
  appui long  : commencer la section suivante / terminer la section en cours
  appui court : en marchant, « un tronc est devant la caméra » ; après un arrêt tiré, début puis fin du balayage

Utilisation (sur le Pi, dans ~/ghalo/wand_pi, environnement ~/ghalo/env activé) :
  python canne.py                                  # Bluetooth GH-W-0001, caméra, bouton GPIO 17
  python canne.py --serie 0002                     # autre numéro de canne
  python canne.py --sans-camera                    # sans caméra (comptage désactivé, le reste marche)
  python canne.py --console < essai_console.ndjson # sans Bluetooth : messages JSON sur le terminal
  python canne.py --console --sans-camera < essai_clics.txt   # idem, avec appuis (lignes vides / « l »)
  python canne.py --console --video essai.mp4 --clics-auto 4 < essai_video.ndjson   # démonstration
  python canne.py -v                               # affiche chaque message échangé

Mode labo (application « Ghalogram Labo ») : test du modèle seul, hors visite. Le téléphone choisit photo, vidéo ou
arbre entier ; le bouton déclenche. Les captures sont gardées dans ~/ghalo/labo/ (voir ghalo_wand/lab.py).

Capteurs de la tête prévus en phase 2.1 (absents du prototype actuel, donc coupés par défaut) :
  python canne.py --imu mpu6050                    # centrale inertielle MPU-6050 (I2C 0x68)
  python canne.py --radar xm125                    # radar 60 GHz Acconeer XM125 (I2C 0x52, WAKE_UP sur GPIO 27)
  L'IMU donne le niveau des fruits par l'inclinaison de la caméra, l'alerte « trop rapide » et la carte de la partie
  balayée ; le radar signale aux arrêts les fruits probablement cachés derrière les feuilles (jamais comptés seuls).

Vue directe de la caméra (Wi-Fi) : http://<adresse du Pi>:8080 dans un navigateur, ou « Vue caméra » dans
l'application. Les cadres autour des oranges montrent ce que voit le modèle ; COMPTAGE / EN ATTENTE dit si les
images comptent. --vue-port 0 pour la couper.
"""
import argparse
import asyncio
import json
import sys
import time
import traceback
from pathlib import Path

from ghalo_wand import __version__
from ghalo_wand.autoclick import AutoClicker
from ghalo_wand.button import GpioButton, StdinReader
from ghalo_wand.counting import CountConfig
from ghalo_wand.lab import LabMode
from ghalo_wand.links import BleLink, ConsoleLink
from ghalo_wand.protocol import NAME_PREFIX, PROTOCOL
from ghalo_wand.session import STATUS_PERIOD_S, WandSession

HOME = Path.home() / "ghalo"
p = argparse.ArgumentParser(description="Programme de la canne Ghalogram")
p.add_argument("--serie", default="0001", help="numéro de la canne (nom Bluetooth GH-W-<numéro>)")
p.add_argument("--console", action="store_true", help="sans Bluetooth : messages JSON sur le terminal")
p.add_argument("--paquet", type=int, default=180, help="octets par notification Bluetooth")
p.add_argument("--journaux", default=str(HOME / "sessions"),
               help="dossier où chaque session est enregistrée (un fichier .ndjson par session)")
p.add_argument("-v", "--bavard", action="store_true", help="affiche chaque message échangé")
g = p.add_argument_group("vision")
g.add_argument("--sans-camera", action="store_true", help="pas de caméra : comptage désactivé")
g.add_argument("--video", help="fichier vidéo à la place de la caméra (temps = temps de la vidéo)")
g.add_argument("--video-ips", type=float, default=5.0, help="images de la vidéo traitées par seconde de vidéo")
g.add_argument("--modele", default=str(HOME / "best_ncnn_model"), help="dossier du modèle NCNN")
g.add_argument("--imgsz", type=int, default=416, help="taille d'entrée du modèle")
g.add_argument("--conf", type=float, default=0.35, help="seuil de confiance des détections")
g.add_argument("--min-images", type=int, default=2, help="une orange doit être vue sur N images pour compter")
g.add_argument("--distance-marche", type=float, default=1.6, help="distance supposée caméra-fruit en marchant (m)")
g.add_argument("--distance-balayage", type=float, default=0.45, help="distance supposée au balayage (m)")
g.add_argument("--seuil-flou", type=float, default=50.0, help="variance du laplacien sous laquelle l'image est floue")
g.add_argument("--balayage-cible", type=float, default=None,
               help="durée d'un balayage complet (s) pour la couverture estimée (40 ; en --clics-auto : --balayage-auto)")
g.add_argument("--vue-port", type=int, default=8080,
               help="port de la vue directe de la caméra en Wi-Fi (0 = pas de vue directe)")
c = p.add_argument_group("capteurs de la tête (phase 2.1)")
c.add_argument("--imu", choices=["aucune", "mpu6050"], default="aucune", help="centrale inertielle de la tête")
c.add_argument("--imu-adresse", type=lambda x: int(x, 0), default=0x68, help="adresse I2C de l'IMU")
c.add_argument("--imu-axes", default="+x+y+z",
               help="axes de l'IMU dans le repère de la caméra (x droite, y bas, z devant), ex. -y+x+z")
c.add_argument("--radar", choices=["aucun", "xm125"], default="aucun", help="radar 60 GHz de la tête")
c.add_argument("--radar-adresse", type=lambda x: int(x, 0), default=0x52, help="adresse I2C du radar")
c.add_argument("--radar-wake-gpio", type=int, default=27, help="broche GPIO (BCM) reliée au WAKE_UP du XM125")
c.add_argument("--i2c-bus", type=int, default=1, help="numéro du bus I2C du Pi")
c.add_argument("--hauteur-camera", type=float, default=1.2, help="hauteur de la caméra en marchant (m), avec l'IMU")
b = p.add_argument_group("bouton")
b.add_argument("--bouton-gpio", type=int, default=17, help="broche GPIO (BCM) du bouton, l'autre fil à la masse")
b.add_argument("--sans-bouton", action="store_true", help="pas de bouton GPIO (clavier seulement)")
s = p.add_argument_group("simulation (avec --video)")
s.add_argument("--clics-auto", type=float, default=None, metavar="N",
               help="début de section et clic de tronc automatiques toutes les N s de vidéo")
s.add_argument("--balayage-auto", type=float, default=6.0, help="durée (s de vidéo) d'un balayage automatique")
args = p.parse_args()
if args.clics_auto and not args.video:
    p.error("--clics-auto demande --video")
if args.video and args.sans_camera:
    p.error("--video et --sans-camera ne vont pas ensemble")
if args.video and (args.imu != "aucune" or args.radar != "aucun"):
    p.error("--imu / --radar suivent le temps réel : pas avec --video")


def event(text: str):
    # in console mode stdout carries the JSON messages: the human lines go to stderr
    print(f"· {text}", file=sys.stderr if args.console else sys.stdout, flush=True)


INFO = {"serial": args.serie, "firmware": __version__,          # the app shows it as "v0.4.0"
        "model_versions": {"detector": "oranges-yolo11n-ncnn", "tracker": "bytetrack"}, "protocol": PROTOCOL}

STEP_TEXT = {"wait_section": "attente d'un troncon", "walking": "marche", "wait_sweep": "arret tire, balayage a lancer",
             "sweeping": "balayage", "done": "parcours fini"}


async def main():
    loop = asyncio.get_running_loop()
    link = None
    vision = None
    video = None
    finished = asyncio.Event()
    auto = AutoClicker(args.clics_auto, args.balayage_auto) if args.clics_auto else None

    if args.video:
        from ghalo_wand.vision import VideoSource
        video = VideoSource(args.video, args.video_ips)
        clock = video.now                            # the whole session runs on the video clock
    else:
        clock = time.monotonic

    def send(m: dict):
        if args.bavard and not args.console:
            event(f"-> {json.dumps(m, ensure_ascii=False)}")
        link.send(m)

    cfg = CountConfig(min_frames=args.min_images, walk_distance_m=args.distance_marche,
                      close_distance_m=args.distance_balayage, cam_height_m=args.hauteur_camera)
    target = args.balayage_cible or (args.balayage_auto if auto else 40.0)

    # ---- sensors of the Phase 2.1 head (I2C): each one is optional, a missing one never stops the wand
    def from_any_thread(text):
        loop.call_soon_threadsafe(event, text)

    imu = radar = None
    if args.imu != "aucune" or args.radar != "aucun":
        try:
            from ghalo_wand.radar import SmbusI2C
            bus = SmbusI2C(args.i2c_bus)
        except Exception as e:
            bus = None
            event(f"bus I2C {args.i2c_bus} indisponible ({e}) : IMU et radar coupés")
        if bus is not None and args.imu == "mpu6050":
            from ghalo_wand.imu import ImuTracker, Mpu6050
            try:
                imu = ImuTracker(Mpu6050(bus, args.imu_adresse), mount=args.imu_axes, clock=clock,
                                 on_event=from_any_thread)
                imu.start()
            except Exception as e:
                imu = None
                event(f"IMU absente ou muette ({e}) : niveau par la position dans l'image, couverture par le temps")
        if bus is not None and args.radar == "xm125":
            from ghalo_wand.radar import RadarReader, Xm125, gpio_wake
            try:
                wake = gpio_wake(args.radar_wake_gpio)
            except Exception as e:
                wake = None
                event(f"WAKE_UP du radar non commandé ({e}) : à relier au 3,3 V")
            radar = RadarReader(Xm125(bus, args.radar_adresse, wake=wake), clock=clock, on_event=from_any_thread)
            radar.start()
            event("radar prêt : il mesure seulement pendant les balayages")

    session = WandSession(send, log_dir=Path(args.journaux), on_event=event, clock=clock,
                          fps=lambda: vision.fps if vision else 0.0, count_cfg=cfg, sweep_target_s=target,
                          imu=imu, radar=radar)

    # ---- lab mode (model test, app « Ghalogram Labo »); its frames come from the vision thread
    def send_lab(m: dict):
        if not session.active:      # during a visit only contract messages reach the phone
            send(m)

    def send_from_any_thread(m: dict):
        loop.call_soon_threadsafe(send_lab, m)

    lab = LabMode(HOME / "labo", send_from_any_thread, on_event=lambda t: loop.call_soon_threadsafe(event, t),
                  model_info={"detector": "oranges-yolo11n-ncnn", "tracker": "bytetrack", "imgsz": args.imgsz,
                              "conf": args.conf, "firmware": __version__},
                  min_frames=args.min_images, fps=lambda: vision.fps if vision else 0.0)

    def guarded(what, fn, *a):
        try:
            fn(*a)
        except Exception as e:                    # a bad message or press must not stop the wand: say it, go on
            event(f"ERREUR ({what}) : {type(e).__name__}: {e}")
            traceback.print_exc()

    def received(m: dict):
        if args.bavard:
            event(f"<- {json.dumps(m, ensure_ascii=False)}")
        mtype = str(m.get("type", ""))
        if mtype.startswith("lab_"):
            if session.active:
                event(f"{mtype} refusé : une visite est en cours")
                return
            guarded(mtype, lab.handle, m)
            return
        if mtype == "session_start":
            lab.stop_for_session()
        guarded(m.get("type"), session.handle, m)

    def pressed(kind: str):
        event(f"appui {'long' if kind == 'long' else 'court'}")
        if lab.active and not session.active:
            guarded("bouton labo", lab.press, kind)
        else:
            guarded("bouton", session.press, kind)

    def auto_presses():
        if auto is None or not session.active:
            return
        sec = session.section
        for kind in auto.presses(clock(), session.step, len(session._clicks), sec.trees_expected if sec else 0):
            pressed(kind)
        if session.step == "done" and args.console:
            session.finish("simulation terminée")
            finished.set()

    def observed(obs):
        guarded("vision", session.on_observation, obs)
        auto_presses()

    def video_ended():
        if session.active and args.console and auto:
            session.finish("fin de la vidéo")
            finished.set()
        elif session.section is not None and session.pending is None:
            pressed("long")                       # end the section: its last tree is sent

    async def on_loop(fn, *a):
        fn(*a)

    # ---- live view over Wi-Fi (camera only)
    preview = None
    if not args.sans_camera and args.vue_port:
        from ghalo_wand.preview import LivePreview

        def state_text():
            if lab.active and not session.active:
                return lab.state_text()
            if not session.active:
                return "pas de seance"
            return ("pause, " if session.paused else "") + STEP_TEXT.get(session.step, session.step or "")
        def live():
            out = {}
            if session.active and session.section is not None:
                out["section_id"] = session.section.section_id
                out["tree"] = len(session._clicks)           # trunks clicked so far in this section
                out["trees_expected"] = session.section.trees_expected
                if session.counter is not None:
                    out["tree_fruits"] = session.counter.open_fruits()
            if session.active and session.sweep is not None and session.step == "sweeping":
                out["sweep_found"] = session.sweep.fruits_found
                out["coverage_pct"] = session._coverage()
                if session.hidden is not None:
                    out["radar_flags_open"] = session.hidden.open_flags
            if lab.active:
                out.update(lab.live())
            return out
        preview = LivePreview(args.vue_port, state=state_text, fps=lambda: vision.fps if vision else 0.0,
                              on_event=lambda t: loop.call_soon_threadsafe(event, t), live=live,
                              files_root=HOME / "labo")
        preview.start()

    def info():
        # view_url (optional, v0.3): where the app finds the live view; absent when there is none
        url = preview.url() if preview else None
        # sensors (v0.4): the ones actually working on this wand
        sensors = (["camera"] if not args.sans_camera else []) + (["imu"] if imu else []) + (["radar"] if radar else [])
        return {**INFO, "sensors": sensors, **({"view_url": url} if url else {})}

    if args.console:
        link = ConsoleLink(received, on_event=event)
    else:
        link = BleLink(f"{NAME_PREFIX}-{args.serie}", info, received, packet_size=args.paquet, on_event=event)
    await link.start()
    event(f"fiche de la canne : {json.dumps(info(), ensure_ascii=False)}")

    # ---- vision (its own thread)
    if not args.sans_camera:
        from ghalo_wand.vision import PiCameraSource, Vision, YoloTracker
        if video:
            # video: the thread waits for each frame to be handled, so the run is the same every time
            def from_thread(obs):
                asyncio.run_coroutine_threadsafe(on_loop(observed, obs), loop).result(timeout=30)

            def gate():
                return (session.active and not session.paused and (auto is not None or session.wants_frames)) \
                    or lab.wants_frames
        else:
            def from_thread(obs):
                loop.call_soon_threadsafe(observed, obs)

            def gate():
                return session.wants_frames or lab.wants_frames    # no inference while idle: less heat
        vision = Vision(video or PiCameraSource(), YoloTracker(args.modele, args.imgsz, args.conf), from_thread,
                        gate=gate, on_end=lambda: loop.call_soon_threadsafe(video_ended),
                        on_event=lambda t: loop.call_soon_threadsafe(event, t), blur_threshold=args.seuil_flou,
                        preview=preview, lab=lab)
        vision.start()
    else:
        event("sans caméra : les arbres seront envoyés avec 0 fruit")

    # ---- button and keyboard
    if not args.sans_bouton:
        GpioButton(args.bouton_gpio, lambda k: loop.call_soon_threadsafe(pressed, k), on_event=event).start()
    StdinReader(link.feed_line if args.console else None, lambda k: loop.call_soon_threadsafe(pressed, k),
                on_event=lambda t: loop.call_soon_threadsafe(event, t)).start()

    n = 0
    next_status = time.monotonic() + STATUS_PERIOD_S
    try:
        while not finished.is_set():
            await asyncio.sleep(0.25)
            guarded("poll", session.poll)
            guarded("labo", lab.tick)
            if time.monotonic() < next_status:
                continue
            next_status += STATUS_PERIOD_S
            guarded("status", session.tick)
            n += 1
            if not args.console and n % 15 == 0:      # every 30 s, one line to show it is alive
                state = (f"session {session.session_id[:8]}… ({session.step}, {session.trees_observed} arbres)"
                         if session.active else "en attente")
                event(f"{state} | reçus {link.received} | envoyés {link.sent} | {vision.fps if vision else 0:.1f} img/s")
        await asyncio.sleep(0.5)                      # let the last lines go out
    finally:
        if vision:
            vision.stop()
        for sensor in (imu, radar):
            if sensor is not None:
                sensor.stop()
        if preview:
            preview.stop()
        await link.stop()


try:
    asyncio.run(main())
except KeyboardInterrupt:
    event("arrêt demandé (Ctrl+C)")
