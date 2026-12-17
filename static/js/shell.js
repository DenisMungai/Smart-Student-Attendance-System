/* Shell behaviour: the mobile navigation drawer and the identity menu.
 *
 * Build-order step 1 adds no other JavaScript. Both controls keep
 * aria-expanded in sync, close on Escape, and return focus to their trigger
 * (UI spec 9).
 */
(function () {
  "use strict";

  var shell = document.getElementById("shell");
  var toggle = document.getElementById("drawer-toggle");
  var sidebar = document.getElementById("sidebar");
  var backdrop = document.getElementById("drawer-backdrop");

  function drawerIsOpen() {
    return shell.classList.contains("shell--drawer-open");
  }

  function openDrawer() {
    shell.classList.add("shell--drawer-open");
    toggle.setAttribute("aria-expanded", "true");
    backdrop.hidden = false;
    var firstLink = sidebar.querySelector("a");
    if (firstLink) {
      firstLink.focus();
    }
  }

  function closeDrawer(returnFocus) {
    shell.classList.remove("shell--drawer-open");
    toggle.setAttribute("aria-expanded", "false");
    backdrop.hidden = true;
    if (returnFocus) {
      toggle.focus();
    }
  }

  if (shell && toggle && sidebar && backdrop) {
    toggle.addEventListener("click", function () {
      if (drawerIsOpen()) {
        closeDrawer(true);
      } else {
        openDrawer();
      }
    });

    backdrop.addEventListener("click", function () {
      closeDrawer(true);
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && drawerIsOpen()) {
        closeDrawer(true);
      }
    });
  }

  var identityTrigger = document.getElementById("identity-trigger");
  var identityMenu = document.getElementById("identity-menu");

  function closeIdentityMenu(returnFocus) {
    identityMenu.hidden = true;
    identityTrigger.setAttribute("aria-expanded", "false");
    if (returnFocus) {
      identityTrigger.focus();
    }
  }

  if (identityTrigger && identityMenu) {
    identityTrigger.addEventListener("click", function () {
      var willOpen = identityMenu.hidden;
      identityMenu.hidden = !willOpen;
      identityTrigger.setAttribute("aria-expanded", willOpen ? "true" : "false");
      if (willOpen) {
        var firstItem = identityMenu.querySelector("button, a");
        if (firstItem) {
          firstItem.focus();
        }
      }
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && !identityMenu.hidden) {
        closeIdentityMenu(true);
      }
    });

    document.addEventListener("click", function (event) {
      if (identityMenu.hidden) {
        return;
      }
      if (!identityMenu.contains(event.target) && !identityTrigger.contains(event.target)) {
        closeIdentityMenu(false);
      }
    });
  }
})();
