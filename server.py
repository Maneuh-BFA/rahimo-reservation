import json
import os
import random
import re
import smtplib
import ssl
import string
from datetime import date, timedelta
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
GMAIL_USER = os.environ.get("GMAIL_USER")
GMAIL_APP_PASSWORD = os.environ.get("GMAIL_APP_PASSWORD")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
TRAJETS_FILE = os.path.join(DATA_DIR, "trajets.json")
RESERVATIONS_FILE = os.path.join(DATA_DIR, "reservations.json")

ROUTES = [
    ("Ouagadougou", "Bobo-Dioulasso", 365),
    ("Bobo-Dioulasso", "Ouagadougou", 365),
    ("Ouagadougou", "Koudougou", 100),
    ("Koudougou", "Ouagadougou", 100),
    ("Ouagadougou", "Ouahigouya", 180),
    ("Ouahigouya", "Ouagadougou", 180),
    ("Ouagadougou", "Kaya", 100),
    ("Kaya", "Ouagadougou", 100),
    ("Ouagadougou", "Fada N'Gourma", 220),
    ("Fada N'Gourma", "Ouagadougou", 220),
    ("Bobo-Dioulasso", "Banfora", 85),
    ("Banfora", "Bobo-Dioulasso", 85),
    ("Ouagadougou", "Dedougou", 230),
    ("Dedougou", "Ouagadougou", 230),
    ("Ouagadougou", "Tenkodogo", 190),
    ("Tenkodogo", "Ouagadougou", 190),
]

COMPAGNIES = ["STAF", "TSR", "Rakieta", "TCV", "Sofitex Voyage"]
HEURES = ["07:00", "14:00"]
NB_JOURS = 10
PLACES_PAR_BUS = 70


def prix_pour_distance(km):
    prix = round(km * 16 / 100) * 100
    return max(prix, 1000)


def generer_trajets():
    trajets = []
    compteur = 1
    aujourdhui = date.today()
    for depart, destination, km in ROUTES:
        for j in range(NB_JOURS):
            jour = aujourdhui + timedelta(days=j)
            for heure in HEURES:
                trajet_id = f"T{compteur:04d}"
                compteur += 1
                places_dispo = PLACES_PAR_BUS
                if random.random() < 0.3:
                    places_dispo = random.randint(0, PLACES_PAR_BUS - 1)
                trajets.append({
                    "id": trajet_id,
                    "depart": depart,
                    "destination": destination,
                    "date": jour.isoformat(),
                    "heure": heure,
                    "prix": prix_pour_distance(km),
                    "compagnie": random.choice(COMPAGNIES),
                    "placesTotal": PLACES_PAR_BUS,
                    "placesDisponibles": places_dispo,
                })
    return trajets


def charger(fichier, defaut):
    if not os.path.exists(fichier):
        return defaut
    with open(fichier, "r", encoding="utf-8") as f:
        return json.load(f)


def sauver(fichier, donnees):
    with open(fichier, "w", encoding="utf-8") as f:
        json.dump(donnees, f, ensure_ascii=False, indent=2)


def initialiser_donnees():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(TRAJETS_FILE):
        sauver(TRAJETS_FILE, generer_trajets())
    if not os.path.exists(RESERVATIONS_FILE):
        sauver(RESERVATIONS_FILE, [])


def generer_reference(reservations_existantes):
    refs = {r["reference"] for r in reservations_existantes}
    while True:
        ref = "RB-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
        if ref not in refs:
            return ref


def envoyer_email_confirmation(reservation):
    if not GMAIL_USER or not GMAIL_APP_PASSWORD:
        print("Email non envoye : GMAIL_USER / GMAIL_APP_PASSWORD non configures.")
        return False

    corps = (
        f"Bonjour {reservation['nom']},\n\n"
        f"Votre reservation RAHIMO est confirmee.\n\n"
        f"Reference : {reservation['reference']}\n"
        f"Trajet : {reservation['depart']} -> {reservation['destination']}\n"
        f"Date : {reservation['date']} a {reservation['heure']}\n"
        f"Compagnie : {reservation['compagnie']}\n"
        f"Places : {reservation['places']}\n"
        f"Montant total : {reservation['montant']} FCFA\n\n"
        f"Conservez cette reference pour verifier ou annuler votre reservation.\n\n"
        f"RAHIMO - Reservation de billets"
    )

    message = EmailMessage()
    message["Subject"] = f"RAHIMO - Confirmation de reservation {reservation['reference']}"
    message["From"] = GMAIL_USER
    message["To"] = reservation["email"]
    message.set_content(corps)

    try:
        contexte = ssl.create_default_context()
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=contexte, timeout=15) as serveur:
            serveur.login(GMAIL_USER, GMAIL_APP_PASSWORD)
            serveur.send_message(message)
        return True
    except Exception as e:
        print(f"Echec envoi email pour {reservation['reference']} : {e}")
        return False


CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".ico": "image/x-icon",
}


class Handler(BaseHTTPRequestHandler):
    def _json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _erreur(self, code, message):
        self._json(code, {"erreur": message})

    def _lire_corps_json(self):
        longueur = int(self.headers.get("Content-Length", 0))
        if longueur == 0:
            return {}
        brut = self.rfile.read(longueur)
        return json.loads(brut.decode("utf-8"))

    def _servir_fichier_statique(self, chemin_url):
        if chemin_url == "/":
            chemin_url = "/index.html"
        chemin_fichier = os.path.normpath(os.path.join(PUBLIC_DIR, chemin_url.lstrip("/")))
        if not chemin_fichier.startswith(PUBLIC_DIR):
            self._erreur(403, "Interdit")
            return
        if not os.path.isfile(chemin_fichier):
            self._erreur(404, "Fichier introuvable")
            return
        ext = os.path.splitext(chemin_fichier)[1]
        content_type = CONTENT_TYPES.get(ext, "application/octet-stream")
        with open(chemin_fichier, "rb") as f:
            contenu = f.read()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(contenu)))
        self.end_headers()
        self.wfile.write(contenu)

    def do_GET(self):
        parsed = urlparse(self.path)
        chemin = parsed.path
        params = parse_qs(parsed.query)

        if chemin == "/api/villes":
            trajets = charger(TRAJETS_FILE, [])
            villes = sorted({t["depart"] for t in trajets} | {t["destination"] for t in trajets})
            self._json(200, {"villes": villes})
            return

        if chemin == "/api/trajets":
            trajets = charger(TRAJETS_FILE, [])
            depart = params.get("depart", [None])[0]
            destination = params.get("destination", [None])[0]
            jour = params.get("date", [None])[0]
            resultat = trajets
            if depart:
                resultat = [t for t in resultat if t["depart"].lower() == depart.lower()]
            if destination:
                resultat = [t for t in resultat if t["destination"].lower() == destination.lower()]
            if jour:
                resultat = [t for t in resultat if t["date"] == jour]
            resultat = sorted(resultat, key=lambda t: (t["date"], t["heure"]))
            self._json(200, {"trajets": resultat})
            return

        if chemin.startswith("/api/reservations/"):
            reference = chemin.rsplit("/", 1)[-1]
            reservations = charger(RESERVATIONS_FILE, [])
            trouvee = next((r for r in reservations if r["reference"] == reference), None)
            if not trouvee:
                self._erreur(404, "Reservation introuvable")
                return
            self._json(200, trouvee)
            return

        if chemin.startswith("/api/"):
            self._erreur(404, "Route API inconnue")
            return

        self._servir_fichier_statique(chemin)

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/reservations":
            try:
                corps = self._lire_corps_json()
            except json.JSONDecodeError:
                self._erreur(400, "JSON invalide")
                return

            trip_id = corps.get("tripId")
            nom = (corps.get("nom") or "").strip()
            telephone = (corps.get("telephone") or "").strip()
            email = (corps.get("email") or "").strip()
            places = corps.get("places")

            if not trip_id or not nom or not telephone or not isinstance(places, int) or places < 1:
                self._erreur(400, "Champs manquants ou invalides (tripId, nom, telephone, places)")
                return
            if not email or not EMAIL_REGEX.match(email):
                self._erreur(400, "Adresse email invalide")
                return

            trajets = charger(TRAJETS_FILE, [])
            trajet = next((t for t in trajets if t["id"] == trip_id), None)
            if not trajet:
                self._erreur(404, "Trajet introuvable")
                return
            if trajet["placesDisponibles"] < places:
                self._erreur(409, f"Places insuffisantes (disponibles: {trajet['placesDisponibles']})")
                return

            trajet["placesDisponibles"] -= places
            sauver(TRAJETS_FILE, trajets)

            reservations = charger(RESERVATIONS_FILE, [])
            reference = generer_reference(reservations)
            reservation = {
                "reference": reference,
                "tripId": trip_id,
                "depart": trajet["depart"],
                "destination": trajet["destination"],
                "date": trajet["date"],
                "heure": trajet["heure"],
                "compagnie": trajet["compagnie"],
                "nom": nom,
                "telephone": telephone,
                "email": email,
                "places": places,
                "montant": trajet["prix"] * places,
                "statut": "confirmee",
            }
            reservation["emailEnvoye"] = envoyer_email_confirmation(reservation)
            reservations.append(reservation)
            sauver(RESERVATIONS_FILE, reservations)
            self._json(201, reservation)
            return

        self._erreur(404, "Route API inconnue")

    def do_DELETE(self):
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/reservations/"):
            reference = parsed.path.rsplit("/", 1)[-1]
            reservations = charger(RESERVATIONS_FILE, [])
            reservation = next((r for r in reservations if r["reference"] == reference), None)
            if not reservation:
                self._erreur(404, "Reservation introuvable")
                return
            if reservation["statut"] == "annulee":
                self._erreur(409, "Reservation deja annulee")
                return

            reservation["statut"] = "annulee"
            sauver(RESERVATIONS_FILE, reservations)

            trajets = charger(TRAJETS_FILE, [])
            trajet = next((t for t in trajets if t["id"] == reservation["tripId"]), None)
            if trajet:
                trajet["placesDisponibles"] = min(trajet["placesTotal"], trajet["placesDisponibles"] + reservation["places"])
                sauver(TRAJETS_FILE, trajets)

            self._json(200, reservation)
            return

        self._erreur(404, "Route API inconnue")

    def log_message(self, format, *args):
        pass


def main():
    initialiser_donnees()
    port = int(os.environ.get("PORT", 8080))
    serveur = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"Serveur de reservation de billets demarre sur http://localhost:{port}")
    if not GMAIL_USER or not GMAIL_APP_PASSWORD:
        print("ATTENTION: GMAIL_USER / GMAIL_APP_PASSWORD non definis, les emails de confirmation ne seront pas envoyes.")
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
