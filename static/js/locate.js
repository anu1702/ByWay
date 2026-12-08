(function () {
  var KEY = "byway-here";
  var MAX_AGE = 120000;

  function read() {
    try {
      var stored = JSON.parse(sessionStorage.getItem(KEY) || "null");
      if (!stored || typeof stored.at !== "number") return null;
      if (Date.now() - stored.at > MAX_AGE) return null;
      return stored;
    } catch (error) {
      return null;
    }
  }

  function write(fix) {
    try {
      sessionStorage.setItem(KEY, JSON.stringify(fix));
    } catch (error) {}
  }

  function ask(callback) {
    if (!navigator.geolocation) {
      write({ok: false, at: Date.now()});
      callback(null);
      return;
    }
    navigator.geolocation.getCurrentPosition(function (position) {
      var fix = {
        ok: true,
        latitude: position.coords.latitude,
        longitude: position.coords.longitude,
        accuracy: position.coords.accuracy,
        at: Date.now()
      };
      write(fix);
      callback(fix);
    }, function () {
      write({ok: false, at: Date.now()});
      callback(null);
    }, {enableHighAccuracy: false, maximumAge: 60000, timeout: 20000});
  }

  function popup() {
    var dialog = document.getElementById("safe-find");
    if (!dialog) {
      dialog = document.createElement("dialog");
      dialog.id = "safe-find";
      dialog.className = "prompt checkin-popup";
      dialog.setAttribute("aria-labelledby", "safe-find-title");
      dialog.innerHTML = '<h2 id="safe-find-title">Finding places</h2><p id="safe-find-note" hidden></p><button class="button" id="safe-find-share" type="button" hidden>Share my location</button>';
      document.body.appendChild(dialog);
    }
    if (!dialog.dataset.bound) {
      dialog.dataset.bound = "1";
      dialog.querySelector("#safe-find-share").addEventListener("click", function () {
        if (typeof dialog._retry === "function") dialog._retry();
      });
    }
    return dialog;
  }

  function showFinding() {
    var dialog = popup();
    dialog.querySelector("#safe-find-title").textContent = "Finding places";
    var note = dialog.querySelector("#safe-find-note");
    note.textContent = "";
    note.hidden = true;
    dialog.querySelector("#safe-find-share").hidden = true;
    if (typeof dialog.showModal === "function" && !dialog.open) dialog.showModal();
  }

  function closeFinding() {
    var dialog = document.getElementById("safe-find");
    if (dialog && dialog.open) dialog.close();
  }

  function askInPopup(onSuccess) {
    var dialog = popup();
    function attempt() {
      showFinding();
      ask(function (fix) {
        if (fix) {
          onSuccess(fix);
          return;
        }
        var missed = dialog.querySelector("#safe-find-note");
        missed.textContent = "Byway could not find your location. Share it to see safe spaces near you.";
        missed.hidden = false;
        dialog.querySelector("#safe-find-share").hidden = false;
      });
    }
    dialog._retry = attempt;
    attempt();
  }

  document.addEventListener("click", function (event) {
    var link = event.target.closest("a[data-ask-location]");
    if (!link || event.defaultPrevented || event.button !== 0) return;
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (link.getAttribute("data-ask-location") === "safe") {
      askInPopup(function () {
        window.location.href = link.href;
      });
      return;
    }
    ask(function () {
      window.location.href = link.href;
    });
  });

  window.bywayLocate = {
    read: read,
    ask: ask,
    showFinding: showFinding,
    closeFinding: closeFinding,
    askInPopup: askInPopup
  };
})();
