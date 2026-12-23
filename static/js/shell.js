/* Shell behaviour: the mobile navigation drawer, the identity menu and the
 * table toolbar.
 *
 * Every control works without this file. The drawer and the identity menu keep
 * aria-expanded in sync, close on Escape, and return focus to their trigger
 * (UI spec 9); the toolbar's filters submit on change only once this script
 * has hidden the Apply button that serves a browser without JavaScript.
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

  /* Table toolbar: submit on change, and only then hide the Apply button. */
  var toolbars = document.querySelectorAll("[data-toolbar]");
  Array.prototype.forEach.call(toolbars, function (form) {
    form.classList.add("toolbar__form--enhanced");
    var selects = form.querySelectorAll("select");
    Array.prototype.forEach.call(selects, function (select) {
      select.addEventListener("change", function () {
        form.submit();
      });
    });
  });

  /* Assigned-courses chips (UI_Design/lecturerRegister.png).
   *
   * The multi-select is the only control posted and works on its own; this
   * mirrors its selection as the removable chips the screenshot shows. Each
   * remove control names the course it drops, so it is never a bare "x" to a
   * screen reader (UI spec 9).
   */
  var chipSelect = document.querySelector("[data-course-chips]");
  var chipList = document.querySelector("[data-chip-list]");

  function courseCode(option) {
    /* The option reads "EDU 306 - Curriculum Studies"; the chip shows the
     * code alone, exactly as the screenshot does. */
    return option.text.split("\u00b7")[0].trim() || option.text;
  }

  function renderChips() {
    chipList.textContent = "";
    var selected = Array.prototype.filter.call(chipSelect.options, function (option) {
      return option.selected;
    });
    chipList.hidden = selected.length === 0;

    selected.forEach(function (option) {
      var code = courseCode(option);
      var item = document.createElement("li");
      item.className = "chip chip--blue";

      var remove = document.createElement("button");
      remove.type = "button";
      remove.className = "chip-list__remove";
      /* aria-label replaces the content for assistive technology, so the
       * control is announced as "Remove EDU 306" rather than as the code and
       * a stray multiplication sign. */
      remove.setAttribute("aria-label", "Remove " + code);
      remove.appendChild(document.createTextNode(code));

      var cross = document.createElement("span");
      cross.setAttribute("aria-hidden", "true");
      cross.textContent = "\u00d7";
      remove.appendChild(cross);

      remove.addEventListener("click", function () {
        option.selected = false;
        renderChips();
        chipSelect.focus();
      });

      item.appendChild(remove);
      chipList.appendChild(item);
    });
  }

  if (chipSelect && chipList) {
    chipSelect.addEventListener("change", renderChips);
    renderChips();
  }

  /* Attendance register (UI_Design/attendance.png).
   *
   * Two enhancements, both of which the server does anyway:
   *
   *   - ticking a row's checkbox fills an empty arrival with the stamp the
   *     register computed, and selects Present, so the row reads back what
   *     the save will write. `core.services.register` performs the identical
   *     resolution on POST, so the control is correct with this file absent.
   *   - only one status menu stays open at a time, and Escape closes it.
   *     <details> is already keyboard-operable without any of this.
   */
  var registerForm = document.querySelector("[data-register]");

  function statusRadios(row) {
    return row.querySelectorAll(".status-menu__radio");
  }

  function syncTrigger(row) {
    var trigger = row.querySelector("[data-status-trigger]");
    var checked = row.querySelector(".status-menu__radio:checked");
    if (!trigger || !checked) {
      return;
    }
    var label = checked.parentNode.textContent.trim();
    var name = trigger.getAttribute("aria-label") || "";
    var student = name.slice("Status for ".length).split(":")[0];

    trigger.textContent = label;
    trigger.className = "status-menu__trigger chip chip--" + (checked.dataset.chipKey || "neutral");
    trigger.setAttribute("aria-label", "Status for " + student + ": " + label + ". Change status.");
  }

  function selectStatus(row, value) {
    Array.prototype.forEach.call(statusRadios(row), function (radio) {
      radio.checked = radio.value === value;
    });
    syncTrigger(row);
  }

  if (registerForm) {
    var stamp = registerForm.getAttribute("data-arrival-stamp") || "";
    var rows = registerForm.querySelectorAll("[data-roster-row]");

    Array.prototype.forEach.call(rows, function (row) {
      var check = row.querySelector(".roster-check__input");
      var arrival = row.querySelector(".roster-time");

      if (check && arrival) {
        check.addEventListener("change", function () {
          if (check.checked) {
            if (!arrival.value) {
              arrival.value = stamp;
            }
            selectStatus(row, "PRESENT");
          } else {
            arrival.value = "";
            selectStatus(row, "ABSENT");
          }
        });
      }

      Array.prototype.forEach.call(statusRadios(row), function (radio) {
        radio.addEventListener("change", function () {
          syncTrigger(row);
          var menu = row.querySelector(".status-menu");
          if (menu) {
            menu.open = false;
          }
          if (check) {
            check.checked = radio.value === "PRESENT" || radio.value === "LATE";
          }
        });
      });
    });

    var menus = registerForm.querySelectorAll(".status-menu");
    Array.prototype.forEach.call(menus, function (menu) {
      menu.addEventListener("toggle", function () {
        if (!menu.open) {
          return;
        }
        Array.prototype.forEach.call(menus, function (other) {
          if (other !== menu) {
            other.open = false;
          }
        });
      });
    });

    document.addEventListener("keydown", function (event) {
      if (event.key !== "Escape") {
        return;
      }
      Array.prototype.forEach.call(menus, function (menu) {
        if (menu.open) {
          menu.open = false;
          var trigger = menu.querySelector("[data-status-trigger]");
          if (trigger) {
            trigger.focus();
          }
        }
      });
    });
  }

  /* Report preview: Print (UI_Design/reportPreview.png).
   *
   * The control is a link to the report's download, which is what a browser
   * with no JavaScript does with it -- the reader still gets the document.
   * Here it becomes the print dialog instead, against the `@media print`
   * rules that drop the sidebar, the top bar and this toolbar.
   */
  var printLinks = document.querySelectorAll("[data-print]");
  Array.prototype.forEach.call(printLinks, function (link) {
    link.addEventListener("click", function (event) {
      event.preventDefault();
      window.print();
    });
  });
})();
