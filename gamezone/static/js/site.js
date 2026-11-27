document.addEventListener("DOMContentLoaded", () => {
    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    // Mobile nav toggle
    const navToggle = document.getElementById("nav-toggle");
    const siteNav = document.getElementById("site-nav");
    if (navToggle && siteNav) {
        navToggle.addEventListener("click", () => {
            const isOpen = siteNav.classList.toggle("is-open");
            navToggle.setAttribute("aria-expanded", String(isOpen));
        });
    }

    // Subtle 3D tilt on desktop for users without reduced-motion preference
    if (!prefersReducedMotion) {
        const cards = document.querySelectorAll(".game-card, .genre-card, .editorial-card");
        cards.forEach((card) => {
            card.addEventListener("mousemove", (event) => {
                const bounds = card.getBoundingClientRect();
                const rotateY = ((event.clientX - bounds.left) / bounds.width - 0.5) * 6;
                const rotateX = ((event.clientY - bounds.top) / bounds.height - 0.5) * -6;
                card.style.transform = `perspective(900px) rotateX(${rotateX}deg) rotateY(${rotateY}deg) translateY(-4px)`;
            });

            card.addEventListener("mouseleave", () => {
                card.style.transform = "";
            });
        });
    }

    // Flash message dismiss buttons
    document.querySelectorAll(".flash-close").forEach((btn) => {
        btn.addEventListener("click", () => {
            const flash = btn.closest(".flash");
            if (flash) flash.remove();
        });
    });

    // Confirmation prompts for destructive actions
    document.querySelectorAll("form[data-confirm]").forEach((form) => {
        form.addEventListener("submit", (event) => {
            const message = form.getAttribute("data-confirm");
            if (message && !window.confirm(message)) {
                event.preventDefault();
            }
        });
    });

    // Booking station interactive workflow
    const bookingForm = document.getElementById("booking-form");
    if (bookingForm) {
        const stationOptions = Array.from(document.querySelectorAll(".station-option"));
        const selectedStationInput = document.getElementById("selected-station-input");
        const durationSelect = document.getElementById("id_duration_hours");
        const dateInput = document.getElementById("id_booking_date");
        const startTimeInput = document.getElementById("id_start_time");
        const filterPills = document.querySelectorAll("[data-station-filter]");

        const summaryStation = document.getElementById("summary-station");
        const summaryRate = document.getElementById("summary-rate");
        const summaryDuration = document.getElementById("summary-duration");
        const summaryWindow = document.getElementById("summary-window");
        const summaryTotal = document.getElementById("summary-total");
        const availabilityBox = document.getElementById("availability-slots");

        const now = new Date();
        const localToday = [
            now.getFullYear(),
            String(now.getMonth() + 1).padStart(2, "0"),
            String(now.getDate()).padStart(2, "0"),
        ].join("-");

        if (dateInput) {
            dateInput.min = localToday;
            if (!dateInput.value) {
                dateInput.value = localToday;
            }
        }

        function computeEndTime(startVal, hours) {
            if (!startVal || !startVal.includes(":")) return "Select time";
            const [hStr, mStr] = startVal.split(":");
            const startMins = parseInt(hStr, 10) * 60 + parseInt(mStr, 10);
            if (Number.isNaN(startMins)) return "Select time";
            const endMins = (startMins + hours * 60) % (24 * 60);
            const endH = String(Math.floor(endMins / 60)).padStart(2, "0");
            const endM = String(endMins % 60).padStart(2, "0");
            return `${startVal} - ${endH}:${endM}`;
        }

        async function refreshAvailability(stationId, dateVal) {
            if (!availabilityBox) return;
            if (!stationId || !dateVal) {
                availabilityBox.innerHTML = '<span class="muted">Select a station and date to view booked windows.</span>';
                return;
            }
            const endpoint = bookingForm.getAttribute("data-availability-url");
            if (!endpoint) return;
            availabilityBox.innerHTML = '<span class="muted">Checking station schedule...</span>';
            try {
                const res = await fetch(`${endpoint}?station=${encodeURIComponent(stationId)}&date=${encodeURIComponent(dateVal)}`, {
                    headers: { "Accept": "application/json" },
                });
                if (!res.ok) throw new Error("Failed");
                const data = await res.json();
                if (!data.slots || data.slots.length === 0) {
                    availabilityBox.innerHTML = '<span class="slot-pill slot-open">All day open on this date</span>';
                    return;
                }
                availabilityBox.innerHTML = "";
                data.slots.forEach((slot) => {
                    const span = document.createElement("span");
                    span.className = "slot-pill";
                    span.textContent = `Booked: ${slot.start} - ${slot.end}`;
                    availabilityBox.appendChild(span);
                });
            } catch (_err) {
                availabilityBox.innerHTML = '<span class="muted">Overlap protection will verify your slot on submit.</span>';
            }
        }

        function updateEstimation() {
            let activeOption = document.querySelector(".station-option.selected");
            if (!activeOption && selectedStationInput && selectedStationInput.value) {
                activeOption = document.querySelector(`.station-option[data-id="${CSS.escape(selectedStationInput.value)}"]`);
                if (activeOption) {
                    activeOption.classList.add("selected");
                    activeOption.setAttribute("aria-checked", "true");
                }
            }

            const hours = durationSelect ? parseInt(durationSelect.value, 10) || 1 : 1;
            if (summaryWindow && startTimeInput) {
                summaryWindow.textContent = computeEndTime(startTimeInput.value, hours);
            }

            if (activeOption) {
                const name = activeOption.getAttribute("data-name") || activeOption.querySelector("h3").textContent;
                const price = parseFloat(activeOption.getAttribute("data-price")) || 0;
                const total = price * hours;
                const stationId = activeOption.getAttribute("data-id") || "";

                if (selectedStationInput) selectedStationInput.value = stationId;
                if (summaryStation) summaryStation.textContent = name;
                if (summaryRate) summaryRate.textContent = `Rs. ${price.toFixed(2)}`;
                if (summaryDuration) summaryDuration.textContent = `${hours} ${hours > 1 ? "Hours" : "Hour"}`;
                if (summaryTotal) summaryTotal.textContent = `Rs. ${total.toFixed(2)}`;
                refreshAvailability(stationId, dateInput ? dateInput.value : "");
            } else {
                if (selectedStationInput) selectedStationInput.value = "";
                if (summaryStation) summaryStation.textContent = "None selected";
                if (summaryRate) summaryRate.textContent = "Rs. 0.00";
                if (summaryDuration) summaryDuration.textContent = `${hours} ${hours > 1 ? "Hours" : "Hour"}`;
                if (summaryTotal) summaryTotal.textContent = "Rs. 0.00";
                refreshAvailability("", "");
            }
        }

        function selectStation(option) {
            stationOptions.forEach((opt) => {
                opt.classList.remove("selected");
                opt.setAttribute("aria-checked", "false");
            });
            option.classList.add("selected");
            option.setAttribute("aria-checked", "true");
            updateEstimation();
        }

        stationOptions.forEach((option) => {
            option.addEventListener("click", () => selectStation(option));
            option.addEventListener("keydown", (event) => {
                if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    selectStation(option);
                }
            });
        });

        filterPills.forEach((pill) => {
            pill.addEventListener("click", () => {
                const targetType = pill.getAttribute("data-station-filter");
                filterPills.forEach((p) => p.classList.remove("is-active"));
                pill.classList.add("is-active");
                stationOptions.forEach((opt) => {
                    const match = targetType === "ALL" || opt.getAttribute("data-type") === targetType;
                    opt.classList.toggle("is-hidden", !match);
                });
            });
        });

        if (durationSelect) durationSelect.addEventListener("change", updateEstimation);
        if (dateInput) dateInput.addEventListener("change", updateEstimation);
        if (startTimeInput) startTimeInput.addEventListener("change", updateEstimation);

        updateEstimation();
    }

    // Quick location filler on Cart page
    const locationInput = document.getElementById("table_or_station");
    if (locationInput) {
        document.querySelectorAll("[data-fill-location]").forEach((btn) => {
            btn.addEventListener("click", () => {
                locationInput.value = btn.getAttribute("data-fill-location") || "";
                locationInput.focus();
            });
        });
    }

    // Progressive enhancement for Cafeteria AJAX Add-to-Tray
    const toast = document.getElementById("toast-banner");
    let toastTimer = null;
    function showToast(message) {
        if (!toast) return;
        toast.textContent = message;
        toast.classList.add("is-visible");
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => toast.classList.remove("is-visible"), 2600);
    }

    document.querySelectorAll("form[data-ajax-cart]").forEach((form) => {
        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            const csrfInput = form.querySelector('input[name="csrfmiddlewaretoken"]');
            const submitBtn = form.querySelector('button[type="submit"]');
            if (submitBtn) submitBtn.disabled = true;

            try {
                const response = await fetch(form.action, {
                    method: "POST",
                    headers: {
                        "X-Requested-With": "XMLHttpRequest",
                        "X-CSRFToken": csrfInput ? csrfInput.value : "",
                    },
                });
                if (response.redirected) {
                    window.location.href = response.url;
                    return;
                }
                const data = await response.json();
                if (!response.ok || !data.ok) {
                    showToast(data.error || "Could not update tray.");
                    return;
                }

                const navBadge = document.getElementById("nav-cart-badge");
                if (navBadge) {
                    navBadge.textContent = data.cart_total_items;
                    navBadge.classList.toggle("is-empty", data.cart_total_items <= 0);
                }

                const headerCartCount = document.getElementById("header-cart-count");
                if (headerCartCount) headerCartCount.textContent = data.cart_total_items;

                const trayCount = document.getElementById("sidebar-cart-count");
                if (trayCount) trayCount.textContent = data.cart_total_items;

                const headerCta = document.getElementById("cafeteria-cart-cta");
                if (headerCta) headerCta.hidden = data.cart_total_items <= 0;

                const traySidebar = document.getElementById("cafeteria-tray-sidebar");
                const shell = document.getElementById("cafeteria-shell");
                if (traySidebar && shell && data.cart_total_items > 0) {
                    traySidebar.hidden = false;
                    shell.classList.add("has-tray");
                }

                const itemBadge = document.querySelector(`[data-item-qty="${data.item_id}"]`);
                if (itemBadge) {
                    itemBadge.textContent = `${data.item_qty} in tray`;
                    itemBadge.hidden = false;
                }

                showToast(`${data.item_name} added to tray (${data.cart_total_items} total).`);
            } catch (_err) {
                form.submit();
            } finally {
                if (submitBtn) submitBtn.disabled = false;
            }
        });
    });
});
