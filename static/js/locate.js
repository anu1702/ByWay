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

  function ask(callback, options) {
    var settings = options || {enableHighAccuracy: false, maximumAge: 60000, timeout: 8000};
    var finished = false;
    function finish(fix) {
      if (finished) return;
      finished = true;
      callback(fix);
    }
    if (!navigator.geolocation) {
      write({ok: false, at: Date.now()});
      finish(null);
      return;
    }
    var timer = setTimeout(function () {
      write({ok: false, at: Date.now()});
      finish(null);
    }, (settings.timeout || 8000) + 1000);
    navigator.geolocation.getCurrentPosition(function (position) {
      clearTimeout(timer);
      var fix = {
        ok: true,
        latitude: position.coords.latitude,
        longitude: position.coords.longitude,
        accuracy: position.coords.accuracy,
        at: Date.now()
      };
      write(fix);
      finish(fix);
    }, function () {
      clearTimeout(timer);
      write({ok: false, at: Date.now()});
      finish(null);
    }, settings);
  }

  function popup() {
    var dialog = document.getElementById("safe-find");
    if (!dialog) {
      dialog = document.createElement("dialog");
      dialog.id = "safe-find";
      dialog.className = "prompt checkin-popup";
      dialog.setAttribute("aria-labelledby", "safe-find-title");
      dialog.innerHTML = '<h2 id="safe-find-title">Finding places</h2><div class="finder" id="safe-find-busy" role="status" aria-label="Looking nearby"></div><p id="safe-find-note" hidden></p><button class="button" id="safe-find-share" type="button" hidden>Allow location sharing</button>';
      document.body.appendChild(dialog);
    }
    if (dialog.parentElement !== document.body) document.body.appendChild(dialog);
    if (!dialog.dataset.bound) {
      dialog.dataset.bound = "1";
      dialog.querySelector("#safe-find-share").addEventListener("click", function () {
        if (typeof dialog._retry === "function") dialog._retry();
      });
    }
    return dialog;
  }

  function setBusy(dialog, busy) {
    var spinner = dialog.querySelector("#safe-find-busy");
    if (spinner) spinner.hidden = !busy;
    dialog.setAttribute("aria-busy", busy ? "true" : "false");
  }

  function showFinding() {
    var dialog = popup();
    dialog.querySelector("#safe-find-title").textContent = "Finding places";
    var note = dialog.querySelector("#safe-find-note");
    note.textContent = "";
    note.hidden = true;
    dialog.querySelector("#safe-find-share").hidden = true;
    setBusy(dialog, true);
    if (typeof dialog.showModal === "function" && !dialog.open) dialog.showModal();
  }

  function closeFinding() {
    var dialog = document.getElementById("safe-find");
    if (dialog && dialog.open) dialog.close();
  }

  function showAllow(message) {
    var dialog = popup();
    dialog.querySelector("#safe-find-title").textContent = "Allow location sharing";
    var note = dialog.querySelector("#safe-find-note");
    note.textContent = message;
    note.hidden = false;
    var share = dialog.querySelector("#safe-find-share");
    share.hidden = false;
    share.textContent = "Allow location sharing";
    setBusy(dialog, false);
    if (typeof dialog.showModal === "function" && !dialog.open) dialog.showModal();
  }

  function sharingOn(callback) {
    var stored = read();
    if (stored && stored.ok) {
      callback(true);
      return;
    }
    if (!navigator.geolocation || !navigator.permissions || !navigator.permissions.query) {
      callback(false);
      return;
    }
    navigator.permissions.query({name: "geolocation"}).then(function (status) {
      callback(status.state === "granted");
    }).catch(function () {
      callback(false);
    });
  }

  function askInPopup(onSuccess) {
    var dialog = popup();
    function findWith(fix) {
      showFinding();
      onSuccess(fix);
    }
    function requestShare() {
      ask(function (fix) {
        if (fix) {
          findWith(fix);
          return;
        }
        showAllow("Byway could not use your location. Allow location sharing, then try again.");
      }, {enableHighAccuracy: false, maximumAge: 120000, timeout: 8000});
    }
    dialog._retry = requestShare;
    sharingOn(function (on) {
      if (!on) {
        showAllow("Turn on location sharing to see open places near you.");
        return;
      }
      var stored = read();
      if (stored && stored.ok) {
        findWith(stored);
        return;
      }
      requestShare();
    });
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
