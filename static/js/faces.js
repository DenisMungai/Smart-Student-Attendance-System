/* Camera behaviour for the verification desk and the enrollment capture screen.
 *
 * Plain ES5-compatible script in the shell.js idiom: no bundler, no framework,
 * no dependency. Loaded only by the two screens that have a camera.
 *
 * Four rules this file keeps:
 *
 *   - Nothing here decides anything. The frame is posted and the server
 *     answers with the rendered panel; matching, consent and attendance are
 *     the service's business. This script moves bytes and swaps HTML.
 *   - No frame is ever stored. The canvas is drawn, encoded, posted and
 *     overwritten by the next one; the stream is stopped when the page is
 *     left (AGENTS.md 12.8).
 *   - CSRF travels with every post, read from the form's own hidden input.
 *     There is no @csrf_exempt anywhere on the server side (AGENTS.md 17).
 *   - Every camera state is written into the status line as words, so a
 *     screen-reader user is told what the camera is doing rather than being
 *     shown a video they cannot see (UI spec 9).
 */
(function () {
  "use strict";

  var JPEG_QUALITY = 0.85;
  var FRAME_WIDTH = 640;

  function text(node, value) {
    if (node) {
      node.textContent = value;
    }
  }

  function setChip(holder, key, label) {
    if (!holder) {
      return;
    }
    holder.innerHTML = "";
    var chip = document.createElement("span");
    chip.className = "chip chip--" + key;
    chip.textContent = label;
    holder.appendChild(chip);
  }

  function csrfToken(form) {
    var input = form.querySelector("input[name=csrfmiddlewaretoken]");
    return input ? input.value : "";
  }

  /* One camera, shared by both screens. */
  function Camera(root, form) {
    this.root = root;
    this.form = form;
    this.video = root.querySelector("[data-camera-video]");
    this.status = root.querySelector("[data-camera-status]");
    this.chip = root.querySelector("[data-camera-chip]");
    this.stream = null;
  }

  Camera.prototype.say = function (message) {
    text(this.status, message);
  };

  Camera.prototype.supported = function () {
    return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
  };

  Camera.prototype.start = function (onReady) {
    var self = this;

    if (!this.supported()) {
      this.say(
        "This browser cannot open a camera, or the page is not served over a " +
          "secure connection. Use the manual register instead."
      );
      setChip(this.chip, "warning", "Camera unavailable");
      return;
    }

    this.say("Requesting camera permission\u2026");
    navigator.mediaDevices
      .getUserMedia({ video: { width: { ideal: FRAME_WIDTH } }, audio: false })
      .then(function (stream) {
        self.stream = stream;
        self.video.srcObject = stream;
        self.video.hidden = false;
        self.video.play();
        setChip(self.chip, "good", "Live");
        self.say("Camera live. The student is in view and ready to be captured.");
        if (onReady) {
          onReady();
        }
      })
      .catch(function () {
        setChip(self.chip, "warning", "Camera blocked");
        self.say(
          "The camera was not allowed. Grant camera permission, or use the " +
            "manual register, which records exactly the same attendance."
        );
      });
  };

  Camera.prototype.stop = function () {
    if (!this.stream) {
      return;
    }
    this.stream.getTracks().forEach(function (track) {
      track.stop();
    });
    this.stream = null;
    this.video.hidden = true;
    setChip(this.chip, "blue", "Standby");
  };

  /* Draw the current video frame and hand the bytes to `send`.
   *
   * The canvas is a local: it holds one frame for as long as it takes to
   * encode it, and nothing keeps a reference afterwards. */
  Camera.prototype.capture = function (send) {
    if (!this.stream || !this.video.videoWidth) {
      this.say("The camera is not running yet. Start the camera first.");
      return;
    }
    var canvas = document.createElement("canvas");
    canvas.width = this.video.videoWidth;
    canvas.height = this.video.videoHeight;
    canvas.getContext("2d").drawImage(this.video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      function (blob) {
        send(blob);
      },
      "image/jpeg",
      JPEG_QUALITY
    );
  };

  function post(url, token, fields, blob, onHtml, onError) {
    var body = new FormData();
    Object.keys(fields).forEach(function (name) {
      body.append(name, fields[name]);
    });
    body.append("frame", blob, "frame.jpg");

    fetch(url, {
      method: "POST",
      headers: { "X-CSRFToken": token, "X-Requested-With": "XMLHttpRequest" },
      body: body,
      credentials: "same-origin"
    })
      .then(function (response) {
        return response.text();
      })
      .then(onHtml)
      .catch(onError);
  }

  function swap(slot, html) {
    slot.innerHTML = html;
  }

  /* --- The verification desk --------------------------------------------- */

  var desk = document.querySelector("[data-desk]");
  if (desk) {
    (function () {
      var form = desk.querySelector("[data-scan-form]");
      var slot = desk.querySelector("[data-result-slot]");
      var select = form.querySelector("select");
      var startButton = form.querySelector("[data-camera-start]");
      var scanButton = form.querySelector("[data-camera-scan]");
      var camera = new Camera(desk, form);

      function sessionChosen() {
        return !!(select && select.value);
      }

      function refreshScanButton() {
        scanButton.disabled = !(camera.stream && sessionChosen());
        if (!sessionChosen()) {
          camera.say(
            "Choose the class session this scan marks attendance for. " +
              "Attendance cannot be recorded without one."
          );
        }
      }

      if (select) {
        select.addEventListener("change", refreshScanButton);
      }

      startButton.addEventListener("click", function () {
        camera.start(refreshScanButton);
      });

      scanButton.addEventListener("click", function () {
        if (!sessionChosen()) {
          refreshScanButton();
          return;
        }
        scanButton.disabled = true;
        camera.say("Scanning\u2026");
        camera.capture(function (blob) {
          post(
            form.getAttribute("action"),
            csrfToken(form),
            { session: select.value },
            blob,
            function (html) {
              swap(slot, html);
              camera.say("Camera live. Scan again when the next student is in view.");
              refreshScanButton();
            },
            function () {
              camera.say(
                "The scan could not reach the server. Use Student ID + manual " +
                  "confirmation to mark this student."
              );
              refreshScanButton();
            }
          );
        });
      });

      window.addEventListener("pagehide", function () {
        camera.stop();
      });
      refreshScanButton();
    })();
  }

  /* --- The enrollment capture screen ------------------------------------- */

  var capture = document.querySelector("[data-capture]");
  if (capture) {
    (function () {
      var form = capture.querySelector("[data-capture-form]");
      var slot = capture.querySelector("[data-capture-slot]");
      var startButton = form.querySelector("[data-camera-start]");
      var sampleButton = form.querySelector("[data-capture-sample]");
      var camera = new Camera(capture, form);

      startButton.addEventListener("click", function () {
        camera.start(function () {
          sampleButton.disabled = false;
        });
      });

      sampleButton.addEventListener("click", function () {
        sampleButton.disabled = true;
        camera.say("Capturing a sample\u2026");
        camera.capture(function (blob) {
          post(
            form.getAttribute("action"),
            csrfToken(form),
            {},
            blob,
            function (html) {
              swap(slot, html);
              camera.say("Camera live. Capture the next sample from a slightly different angle.");
              sampleButton.disabled = false;
            },
            function () {
              camera.say(
                "That sample could not reach the server. Try again, or continue " +
                  "with manual attendance."
              );
              sampleButton.disabled = false;
            }
          );
        });
      });

      window.addEventListener("pagehide", function () {
        camera.stop();
      });
    })();
  }
})();
