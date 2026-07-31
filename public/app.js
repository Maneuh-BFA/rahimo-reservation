const selectDepart = document.getElementById("depart");
const selectDestination = document.getElementById("destination");
const inputDate = document.getElementById("date");

const formRecherche = document.getElementById("form-recherche");
const resultatsSection = document.getElementById("resultats-section");
const resultatsDiv = document.getElementById("resultats");

const reservationSection = document.getElementById("reservation-section");
const recapTrajetDiv = document.getElementById("recap-trajet");
const formReservation = document.getElementById("form-reservation");
const annulerReservationBtn = document.getElementById("annuler-reservation");

const confirmationSection = document.getElementById("confirmation-section");
const confirmationContenu = document.getElementById("confirmation-contenu");
const nouvelleRechercheBtn = document.getElementById("nouvelle-recherche");

const formVerification = document.getElementById("form-verification");
const refVerificationInput = document.getElementById("ref-verification");
const resultatVerificationDiv = document.getElementById("resultat-verification");

let trajetSelectionne = null;

function formaterPrix(prix) {
  return prix.toLocaleString("fr-FR") + " FCFA";
}

function formaterDate(iso) {
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString("fr-FR", { weekday: "short", day: "2-digit", month: "short", year: "numeric" });
}

async function chargerVilles() {
  const res = await fetch("/api/villes");
  const data = await res.json();
  const villes = data.villes || [];
  for (const select of [selectDepart, selectDestination]) {
    select.innerHTML = "";
    for (const ville of villes) {
      const option = document.createElement("option");
      option.value = ville;
      option.textContent = ville;
      select.appendChild(option);
    }
  }
  if (villes.includes("Ouagadougou")) selectDepart.value = "Ouagadougou";
  if (villes.includes("Bobo-Dioulasso")) selectDestination.value = "Bobo-Dioulasso";
}

function initDateParDefaut() {
  const demain = new Date();
  demain.setDate(demain.getDate() + 1);
  inputDate.value = demain.toISOString().slice(0, 10);
}

function afficherTrajets(trajets) {
  resultatsDiv.innerHTML = "";
  if (trajets.length === 0) {
    resultatsDiv.innerHTML = '<p class="msg-erreur">Aucun trajet trouve pour cette recherche.</p>';
    return;
  }
  for (const trajet of trajets) {
    const carte = document.createElement("div");
    carte.className = "trajet-carte";
    const complet = trajet.placesDisponibles <= 0;
    carte.innerHTML = `
      <div class="trajet-info">
        <span class="trajet-compagnie">${trajet.compagnie}</span>
        <span class="trajet-details">${formaterDate(trajet.date)} - ${trajet.heure}</span>
        <span class="trajet-details">${trajet.depart} -> ${trajet.destination}</span>
        ${complet ? '<span class="trajet-complet">Complet</span>' : `<span class="trajet-details">${trajet.placesDisponibles} places disponibles</span>`}
      </div>
      <div>
        <div class="trajet-prix">${formaterPrix(trajet.prix)}</div>
        <button ${complet ? "disabled" : ""} data-id="${trajet.id}">Reserver</button>
      </div>
    `;
    const bouton = carte.querySelector("button");
    if (!complet) {
      bouton.addEventListener("click", () => ouvrirReservation(trajet));
    }
    resultatsDiv.appendChild(carte);
  }
}

formRecherche.addEventListener("submit", async (e) => {
  e.preventDefault();
  const params = new URLSearchParams({
    depart: selectDepart.value,
    destination: selectDestination.value,
    date: inputDate.value,
  });
  const res = await fetch(`/api/trajets?${params.toString()}`);
  const data = await res.json();
  resultatsSection.hidden = false;
  reservationSection.hidden = true;
  confirmationSection.hidden = true;
  afficherTrajets(data.trajets || []);
  resultatsSection.scrollIntoView({ behavior: "smooth" });
});

function ouvrirReservation(trajet) {
  trajetSelectionne = trajet;
  recapTrajetDiv.innerHTML = `
    <strong>${trajet.depart} -> ${trajet.destination}</strong><br>
    ${formaterDate(trajet.date)} a ${trajet.heure} - ${trajet.compagnie}<br>
    Prix unitaire : ${formaterPrix(trajet.prix)}
  `;
  document.getElementById("places").max = trajet.placesDisponibles;
  document.getElementById("places").value = 1;
  reservationSection.hidden = false;
  confirmationSection.hidden = true;
  reservationSection.scrollIntoView({ behavior: "smooth" });
}

annulerReservationBtn.addEventListener("click", () => {
  reservationSection.hidden = true;
  trajetSelectionne = null;
});

formReservation.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!trajetSelectionne) return;

  const nom = document.getElementById("nom").value.trim();
  const telephone = document.getElementById("telephone").value.trim();
  const email = document.getElementById("email").value.trim();
  const places = parseInt(document.getElementById("places").value, 10);

  const res = await fetch("/api/reservations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tripId: trajetSelectionne.id, nom, telephone, email, places }),
  });
  const data = await res.json();

  if (!res.ok) {
    alert(data.erreur || "Erreur lors de la reservation.");
    return;
  }

  confirmationContenu.innerHTML = `
    <p class="reference">${data.reference}</p>
    <p>${data.depart} -> ${data.destination}<br>
    ${formaterDate(data.date)} a ${data.heure} - ${data.compagnie}<br>
    Passager : ${data.nom} (${data.telephone}, ${data.email})<br>
    Places : ${data.places}<br>
    Montant total : ${formaterPrix(data.montant)}</p>
    <p>Conservez cette reference pour verifier ou annuler votre reservation.</p>
    <p>${data.emailEnvoye ? "Un email de confirmation vous a ete envoye." : "Email de confirmation non envoye (service email indisponible)."}</p>
  `;
  reservationSection.hidden = true;
  confirmationSection.hidden = false;
  formReservation.reset();
  trajetSelectionne = null;
  confirmationSection.scrollIntoView({ behavior: "smooth" });
});

nouvelleRechercheBtn.addEventListener("click", () => {
  confirmationSection.hidden = true;
  formRecherche.scrollIntoView({ behavior: "smooth" });
});

formVerification.addEventListener("submit", async (e) => {
  e.preventDefault();
  const reference = refVerificationInput.value.trim().toUpperCase();
  resultatVerificationDiv.innerHTML = "";
  const res = await fetch(`/api/reservations/${encodeURIComponent(reference)}`);
  const data = await res.json();

  if (!res.ok) {
    resultatVerificationDiv.innerHTML = `<p class="msg-erreur">${data.erreur || "Reservation introuvable."}</p>`;
    return;
  }

  const estAnnulee = data.statut === "annulee";
  resultatVerificationDiv.innerHTML = `
    <div class="recap">
      <span class="statut-badge statut-${data.statut}">${estAnnulee ? "Annulee" : "Confirmee"}</span>
      <p>${data.depart} -> ${data.destination}<br>
      ${formaterDate(data.date)} a ${data.heure} - ${data.compagnie}<br>
      Passager : ${data.nom} (${data.telephone})<br>
      Places : ${data.places}<br>
      Montant total : ${formaterPrix(data.montant)}</p>
      ${estAnnulee ? "" : '<button id="btn-annuler-resa">Annuler cette reservation</button>'}
    </div>
  `;

  if (!estAnnulee) {
    document.getElementById("btn-annuler-resa").addEventListener("click", async () => {
      const resDel = await fetch(`/api/reservations/${encodeURIComponent(reference)}`, { method: "DELETE" });
      if (resDel.ok) {
        formVerification.dispatchEvent(new Event("submit"));
      }
    });
  }
});

chargerVilles();
initDateParDefaut();
