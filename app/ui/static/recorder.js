/*
 * Audioaufnahme, Ansagen-Empfang und PWA-Registrierung.
 *
 * Aufnahme braucht zwangslaeufig JavaScript: MediaRecorder ist eine
 * Browser-API, es gibt dafuer keinen serverseitigen Ersatzpfad wie beim
 * Textformular in oberflaeche.py. Das ist eine Grenze der Web-Plattform,
 * keine selbst gewaehlte Abhaengigkeit.
 *
 * Bewusste Grenze, siehe HANDOFF.md Abschnitt 4: die Aufnahme laeuft nur,
 * solange diese Seite im Vordergrund ist. Sperrt sich der Bildschirm oder
 * wechselt die App, stoppt der Browser das Mikrofon. Das wird unten erklaert,
 * nicht umgangen.
 */
(function () {
  "use strict";

  var MAX_UPLOAD_MB = 25;

  function element(tag, klasse, text) {
    var el = document.createElement(tag);
    if (klasse) el.className = klasse;
    if (text !== undefined) el.textContent = text;
    return el;
  }

  function waehleMimeTyp() {
    var kandidaten = [
      "audio/webm;codecs=opus",
      "audio/webm",
      "audio/ogg;codecs=opus",
      "audio/ogg",
    ];
    for (var i = 0; i < kandidaten.length; i++) {
      if (window.MediaRecorder && MediaRecorder.isTypeSupported(kandidaten[i])) {
        return kandidaten[i];
      }
    }
    return "";
  }

  function AufnahmeSteuerung(wurzel) {
    this.wurzel = wurzel;
    this.status = wurzel.querySelector("[data-rolle=aufnahme-status]");
    this.ergebnis = wurzel.querySelector("[data-rolle=aufnahme-ergebnis]");
    this.knopfDruck = wurzel.querySelector("[data-rolle=knopf-druck]");
    this.knopfSitzung = wurzel.querySelector("[data-rolle=knopf-sitzung]");
    this.rekorder = null;
    this.teile = [];
    this.sitzungLaeuft = false;
    this.bindeEreignisse();
  }

  AufnahmeSteuerung.prototype.bindeEreignisse = function () {
    var das = this;

    if (!window.MediaRecorder || !navigator.mediaDevices) {
      this.setzeStatus(
        "Dieser Browser unterstuetzt keine Audioaufnahme (MediaRecorder fehlt)."
      );
      this.knopfDruck.disabled = true;
      this.knopfSitzung.disabled = true;
      return;
    }

    var starteDruck = function (ereignis) {
      ereignis.preventDefault();
      das.starteAufnahme("druck");
    };
    var beendeDruck = function () {
      if (das.rekorder && das.rekorder.state === "recording" && das.modus === "druck") {
        das.beendeAufnahme();
      }
    };

    this.knopfDruck.addEventListener("mousedown", starteDruck);
    this.knopfDruck.addEventListener("touchstart", starteDruck, { passive: false });
    this.knopfDruck.addEventListener("mouseup", beendeDruck);
    this.knopfDruck.addEventListener("mouseleave", beendeDruck);
    this.knopfDruck.addEventListener("touchend", beendeDruck);

    this.knopfSitzung.addEventListener("click", function () {
      if (das.sitzungLaeuft) {
        das.beendeAufnahme();
      } else {
        das.starteAufnahme("sitzung");
      }
    });

    // Aufnahme stoppt automatisch, wenn die Seite in den Hintergrund geht.
    // Das ist die bewusste Grenze aus HANDOFF.md Abschnitt 4, hier nur
    // sauber beendet statt den Browser abreissen zu lassen.
    document.addEventListener("visibilitychange", function () {
      if (document.hidden && das.rekorder && das.rekorder.state === "recording") {
        das.setzeStatus(
          "Aufnahme beendet: die Seite wurde in den Hintergrund gelegt."
        );
        das.beendeAufnahme();
      }
    });
  };

  AufnahmeSteuerung.prototype.setzeStatus = function (text) {
    this.status.textContent = text;
  };

  AufnahmeSteuerung.prototype.starteAufnahme = function (modus) {
    var das = this;
    if (this.rekorder && this.rekorder.state === "recording") {
      return;
    }
    this.modus = modus;
    navigator.mediaDevices
      .getUserMedia({ audio: true })
      .then(function (strom) {
        var mimeTyp = waehleMimeTyp();
        das.rekorder = mimeTyp
          ? new MediaRecorder(strom, { mimeType: mimeTyp })
          : new MediaRecorder(strom);
        das.teile = [];

        das.rekorder.addEventListener("dataavailable", function (ereignis) {
          if (ereignis.data && ereignis.data.size > 0) {
            das.teile.push(ereignis.data);
          }
        });

        das.rekorder.addEventListener("stop", function () {
          strom.getTracks().forEach(function (spur) {
            spur.stop();
          });
          das.sendeAufnahme();
        });

        das.rekorder.start();
        if (modus === "sitzung") {
          das.sitzungLaeuft = true;
          das.knopfSitzung.textContent = "Sitzung beenden";
        }
        das.setzeStatus(
          modus === "druck"
            ? "Aufnahme laeuft, Knopf loslassen zum Beenden."
            : "Sitzungsaufnahme laeuft."
        );
      })
      .catch(function (fehler) {
        das.setzeStatus(
          "Mikrofon nicht verfuegbar: " + fehler.name + ". Zugriff in den Browser-Einstellungen erlauben."
        );
      });
  };

  AufnahmeSteuerung.prototype.beendeAufnahme = function () {
    if (this.rekorder && this.rekorder.state === "recording") {
      this.rekorder.stop();
    }
    this.sitzungLaeuft = false;
    this.knopfSitzung.textContent = "Sitzung starten";
  };

  AufnahmeSteuerung.prototype.sendeAufnahme = function () {
    var das = this;
    if (!this.teile.length) {
      this.setzeStatus("Keine Audiodaten aufgenommen.");
      return;
    }
    var blob = new Blob(this.teile, { type: this.teile[0].type || "audio/webm" });
    if (blob.size > MAX_UPLOAD_MB * 1024 * 1024) {
      this.setzeStatus(
        "Aufnahme zu gross (" + Math.round(blob.size / 1024 / 1024) + " MB), Grenze liegt bei " + MAX_UPLOAD_MB + " MB."
      );
      return;
    }

    this.setzeStatus(
      "Wird verarbeitet: Transkription und Erkennung von Aufgaben und Terminen. " +
        "Das dauert je nach Laenge einige Sekunden bis wenige Minuten."
    );
    this.ergebnis.innerHTML = "";

    var formular = new FormData();
    formular.append("audio", blob, "aufnahme" + (waehleMimeTyp().indexOf("ogg") >= 0 ? ".ogg" : ".webm"));

    var start = performance.now();
    fetch("/v1/aufnahme", { method: "POST", body: formular })
      .then(function (antwort) {
        if (!antwort.ok) {
          return antwort.json().then(function (daten) {
            throw new Error(daten.detail || ("HTTP " + antwort.status));
          });
        }
        return antwort.json();
      })
      .then(function (daten) {
        var clientDauerS = ((performance.now() - start) / 1000).toFixed(1);
        das.setzeStatus("Verarbeitet in " + clientDauerS + " Sekunden.");
        das.zeigeErgebnis(daten);
      })
      .catch(function (fehler) {
        das.setzeStatus("Fehler bei der Verarbeitung: " + fehler.message);
      });
  };

  AufnahmeSteuerung.prototype.zeigeErgebnis = function (daten) {
    this.ergebnis.innerHTML = "";

    var bestaetigung = element("p", "bestaetigung", daten.bestaetigung_text);
    this.ergebnis.appendChild(bestaetigung);

    if (daten.bestaetigung_audio_base64) {
      this.ergebnis.appendChild(baueAudioAbspieler(daten.bestaetigung_audio_base64));
    }

    if (daten.transkript) {
      var transkriptBox = element("details", "transkript");
      var zusammenfassung = element("summary", null, "Transkript anzeigen");
      transkriptBox.appendChild(zusammenfassung);
      transkriptBox.appendChild(element("p", null, daten.transkript));
      this.ergebnis.appendChild(transkriptBox);
    }

    if (daten.aufgaben && daten.aufgaben.length) {
      var aufgabenListe = element("ul", "aufgaben");
      daten.aufgaben.forEach(function (aufgabe) {
        var text = aufgabe.text + (aufgabe.faellig_am ? " (faellig " + aufgabe.faellig_am + ")" : "");
        aufgabenListe.appendChild(element("li", null, text));
      });
      this.ergebnis.appendChild(element("h3", null, "Aufgaben"));
      this.ergebnis.appendChild(aufgabenListe);
    }

    if (daten.termine && daten.termine.length) {
      var termineListe = element("ul", "termine");
      daten.termine.forEach(function (termin) {
        var status = termin.kalender_geschrieben ? "im Kalender" : "Kalender nicht erreichbar";
        termineListe.appendChild(
          element("li", null, termin.titel + ", " + termin.beginn + " (" + status + ")")
        );
      });
      this.ergebnis.appendChild(element("h3", null, "Termine"));
      this.ergebnis.appendChild(termineListe);
    }

    if (daten.notizen && daten.notizen.length) {
      var notizenListe = element("ul", "notizen");
      daten.notizen.forEach(function (notiz) {
        notizenListe.appendChild(element("li", null, notiz));
      });
      this.ergebnis.appendChild(element("h3", null, "Notizen"));
      this.ergebnis.appendChild(notizenListe);
    }

    if (daten.uebersprungene_eintraege) {
      this.ergebnis.appendChild(
        element(
          "p",
          "hinweis",
          daten.uebersprungene_eintraege + " Eintrag/Eintraege konnten nicht ausgewertet werden."
        )
      );
    }
  };

  function baueAudioAbspieler(base64Wav) {
    // Kein Autoplay: die meisten Browser blockieren Ton ohne vorausgehende
    // Nutzerinteraktion. Ein Abspiel-Knopf statt eines automatischen Starts.
    var audio = element("audio");
    audio.controls = true;
    audio.src = "data:audio/wav;base64," + base64Wav;
    return audio;
  }

  function AnsagenEmpfaenger(wurzel) {
    this.liste = wurzel.querySelector("[data-rolle=ansagen-liste]");
    this.holeUnabgeholte();
    this.verbindeStrom();
  }

  AnsagenEmpfaenger.prototype.holeUnabgeholte = function () {
    var das = this;
    fetch("/v1/ansagen/unabgeholt")
      .then(function (antwort) {
        return antwort.ok ? antwort.json() : [];
      })
      .then(function (ansagen) {
        ansagen.forEach(function (ansage) {
          das.fuegeHinzu(ansage);
        });
      })
      .catch(function () {
        /* Ohne Verbindung bleibt die Liste leer, kein harter Fehler in der UI. */
      });
  };

  AnsagenEmpfaenger.prototype.verbindeStrom = function () {
    var das = this;
    if (!window.EventSource) {
      return;
    }
    var quelle = new EventSource("/v1/ansagen/strom");
    quelle.onmessage = function (ereignis) {
      var ansageId = ereignis.data;
      fetch("/v1/ansagen/" + ansageId)
        .then(function (antwort) {
          return antwort.json();
        })
        .then(function (ansage) {
          das.fuegeHinzu(ansage);
        });
    };
    // Kein erneuter Verbindungsaufbau von Hand noetig: EventSource baut die
    // Verbindung nach einem Abbruch selbst wieder auf.
  };

  AnsagenEmpfaenger.prototype.fuegeHinzu = function (ansage) {
    var eintrag = element("li", "ansage");
    eintrag.appendChild(element("span", "ansage-text", ansage.text));
    if (ansage.audio_base64) {
      eintrag.appendChild(baueAudioAbspieler(ansage.audio_base64));
    }
    fetch("/v1/ansagen/" + ansage.id + "/abgeholt", { method: "POST" }).catch(function () {});
    this.liste.insertBefore(eintrag, this.liste.firstChild);
  };

  function registriereServiceWorker() {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/static/service-worker.js").catch(function () {
        /* Ohne Service Worker bleibt die Seite normal nutzbar, nur nicht installierbar. */
      });
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    var aufnahmeWurzel = document.querySelector("[data-rolle=aufnahme]");
    if (aufnahmeWurzel) {
      new AufnahmeSteuerung(aufnahmeWurzel);
    }
    var ansagenWurzel = document.querySelector("[data-rolle=ansagen]");
    if (ansagenWurzel) {
      new AnsagenEmpfaenger(ansagenWurzel);
    }
    registriereServiceWorker();
  });
})();
