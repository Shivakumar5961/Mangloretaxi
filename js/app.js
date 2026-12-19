/* ==========================================
   MANGALORE TAXI CORPORATION
   Interactive UX/UI & Booking Controller
   ========================================== */

(() => {
    'use strict';

    const WHATSAPP_NUMBER = '918123773271';
    const $ = (sel, root = document) => root.querySelector(sel);
    const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

    const getTodayDate = () => {
        const now = new Date();
        const y = now.getFullYear();
        const m = String(now.getMonth() + 1).padStart(2, '0');
        const d = String(now.getDate()).padStart(2, '0');
        return `${y}-${m}-${d}`;
    };

    const escapeHtml = (str) =>
        String(str ?? '').replace(/[&<>"']/g, (ch) => ({
            '&': '&amp;',
            '<': '&lt;',
            '>': '&gt;',
            '"': '&quot;',
            "'": '&#39;'
        }[ch]));

    /* Toast Notification */
    let toastTimer;
    const showToast = (msg) => {
        const toastEl = $('#toast');
        if (!toastEl) return;
        toastEl.textContent = msg;
        toastEl.classList.add('show');
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => toastEl.classList.remove('show'), 3600);
    };

    /* Year in Footer & Min Dates */
    const yearEl = $('#year');
    if (yearEl) yearEl.textContent = String(new Date().getFullYear());

    const today = getTodayDate();
    ['#quickDate', '#travelDate'].forEach((sel) => {
        const input = $(sel);
        if (input) {
            input.min = today;
            if (!input.value) input.value = today;
        }
    });

    /* Header Scroll & Progress Bar */
    const header = $('#siteHeader');
    const scrollProgress = $('#scrollProgress');
    const navLinks = $$('.nav-link');
    const sections = navLinks
        .map((link) => $(link.getAttribute('href')))
        .filter(Boolean);

    const onScroll = () => {
        const y = window.scrollY;
        if (header) header.classList.toggle('scrolled', y > 30);

        if (scrollProgress) {
            const docHeight = document.documentElement.scrollHeight - window.innerHeight;
            const pct = docHeight > 0 ? Math.min(100, (y / docHeight) * 100) : 0;
            scrollProgress.style.width = `${pct}%`;
        }

        let currentId = 'home';
        for (const sec of sections) {
            if (y + 160 >= sec.offsetTop) {
                currentId = sec.id;
            }
        }
        navLinks.forEach((link) => {
            link.classList.toggle('active', link.getAttribute('href') === `#${currentId}`);
        });
    };

    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();

    /* Mobile Navigation */
    const menuToggle = $('#menuToggle');
    const mainNav = $('#mainNav');

    if (menuToggle && mainNav) {
        menuToggle.addEventListener('click', () => {
            const isOpen = mainNav.classList.toggle('open');
            menuToggle.classList.toggle('open', isOpen);
            menuToggle.setAttribute('aria-expanded', String(isOpen));
        });

        $$('a', mainNav).forEach((link) => {
            link.addEventListener('click', () => {
                mainNav.classList.remove('open');
                menuToggle.classList.remove('open');
                menuToggle.setAttribute('aria-expanded', 'false');
            });
        });
    }

    /* Scroll Reveal Animations */
    const revealEls = $$('.reveal-up');
    if ('IntersectionObserver' in window) {
        const revealObs = new IntersectionObserver(
            (entries, observer) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        entry.target.classList.add('in-view');
                        observer.unobserve(entry.target);
                    }
                });
            },
            { threshold: 0.12, rootMargin: '0px 0px -30px 0px' }
        );
        revealEls.forEach((el) => revealObs.observe(el));
    } else {
        revealEls.forEach((el) => el.classList.add('in-view'));
    }

    /* Animated Counters */
    const counters = $$('.counter');
    const animateCounter = (el) => {
        const target = Number(el.dataset.target || 0);
        const duration = 1400;
        const start = performance.now();

        const step = (now) => {
            const progress = Math.min(1, (now - start) / duration);
            const eased = 1 - Math.pow(1 - progress, 3);
            el.textContent = Math.round(target * eased).toLocaleString('en-IN');
            if (progress < 1) {
                requestAnimationFrame(step);
            }
        };
        requestAnimationFrame(step);
    };

    if ('IntersectionObserver' in window && counters.length) {
        const counterObs = new IntersectionObserver(
            (entries, observer) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        animateCounter(entry.target);
                        observer.unobserve(entry.target);
                    }
                });
            },
            { threshold: 0.5 }
        );
        counters.forEach((c) => counterObs.observe(c));
    } else {
        counters.forEach((c) => {
            c.textContent = Number(c.dataset.target || 0).toLocaleString('en-IN');
        });
    }

    /* Fleet Filter Tabs */
    const filterBtns = $$('.filter-btn');
    const vehicleCards = $$('.vehicle-card');

    filterBtns.forEach((btn) => {
        btn.addEventListener('click', () => {
            const filter = btn.dataset.filter;
            filterBtns.forEach((b) => {
                const active = b === btn;
                b.classList.toggle('active', active);
                b.setAttribute('aria-selected', String(active));
            });

            vehicleCards.forEach((card) => {
                const match = filter === 'all' || card.dataset.category === filter;
                card.classList.toggle('is-hidden', !match);
                if (match) card.classList.add('in-view');
            });
        });
    });

    /* Booking Form & Live Trip Summary Sync */
    const bookingForm = $('#bookingForm');
    const pickupInput = $('#pickupLocation');
    const dropInput = $('#dropLocation');
    const tripTypeSelect = $('#tripType');
    const travelDateInput = $('#travelDate');
    const pickupTimeInput = $('#pickupTime');
    const vehicleSelect = $('#vehicleSelect');
    const passengersInput = $('#passengersCount');

    const previewPickup = $('#previewPickup');
    const previewDrop = $('#previewDrop');
    const previewVehicle = $('#previewVehicle');
    const previewDateTime = $('#previewDateTime');
    const previewTripType = $('#previewTripType');
    const previewPassengers = $('#previewPassengers');

    const syncLiveTicket = () => {
        if (previewPickup) previewPickup.textContent = pickupInput?.value.trim() || 'Not specified yet';
        if (previewDrop) previewDrop.textContent = dropInput?.value.trim() || 'Not specified yet';
        if (previewVehicle) {
            const selectedOpt = vehicleSelect?.options[vehicleSelect.selectedIndex];
            previewVehicle.textContent = vehicleSelect?.value ? selectedOpt.text : 'Choose a vehicle';
        }
        if (previewTripType) previewTripType.textContent = tripTypeSelect?.value || '—';
        if (previewPassengers) previewPassengers.textContent = passengersInput?.value || '1';
        if (previewDateTime) {
            const d = travelDateInput?.value;
            const t = pickupTimeInput?.value;
            if (d && t) previewDateTime.textContent = `${d} at ${t}`;
            else if (d) previewDateTime.textContent = d;
            else previewDateTime.textContent = 'Select date & time';
        }
    };

    [pickupInput, dropInput, tripTypeSelect, travelDateInput, pickupTimeInput, vehicleSelect, passengersInput]
        .filter(Boolean)
        .forEach((el) => {
            el.addEventListener('input', syncLiveTicket);
            el.addEventListener('change', syncLiveTicket);
        });
    syncLiveTicket();

    const focusBookingSection = () => {
        const bookingSec = $('#booking');
        if (bookingSec) bookingSec.scrollIntoView({ behavior: 'smooth' });
        if (bookingForm) {
            bookingForm.classList.remove('highlight-pulse');
            void bookingForm.offsetWidth;
            bookingForm.classList.add('highlight-pulse');
        }
    };

    /* Vehicle Card "Book" Buttons */
    $$('.book-vehicle').forEach((btn) => {
        btn.addEventListener('click', () => {
            const vehicleVal = btn.dataset.vehicle;
            if (vehicleSelect && vehicleVal) {
                vehicleSelect.value = vehicleVal;
                syncLiveTicket();
            }
            focusBookingSection();
            showToast(`Selected ${vehicleVal}. Complete your trip details below.`);
        });
    });

    /* Popular Route Chips */
    $$('.route-chip').forEach((chip) => {
        chip.addEventListener('click', () => {
            if (pickupInput) pickupInput.value = chip.dataset.pickup || '';
            if (dropInput) dropInput.value = chip.dataset.drop || '';
            if (tripTypeSelect && chip.dataset.type) tripTypeSelect.value = chip.dataset.type;
            syncLiveTicket();
            focusBookingSection();
            showToast(`Route applied: ${chip.textContent.trim()}`);
        });
    });

    /* Hero Quick Form -> Main Booking Form */
    const quickBookForm = $('#quickBookForm');
    if (quickBookForm) {
        quickBookForm.addEventListener('submit', (e) => {
            e.preventDefault();
            const qPickup = $('#quickPickup')?.value.trim();
            const qDrop = $('#quickDrop')?.value.trim();
            const qType = $('#quickTripType')?.value;
            const qDate = $('#quickDate')?.value;

            if (pickupInput && qPickup) pickupInput.value = qPickup;
            if (dropInput && qDrop) dropInput.value = qDrop;
            if (tripTypeSelect && qType) tripTypeSelect.value = qType;
            if (travelDateInput && qDate) travelDateInput.value = qDate;

            syncLiveTicket();
            focusBookingSection();
            showToast('Trip details carried over! Choose your vehicle to confirm.');
        });
    }

    /* Confirmation Modal */
    const bookingModal = $('#bookingModal');
    const modalRefId = $('#modalRefId');
    const modalSummary = $('#modalSummary');
    const modalWhatsappBtn = $('#modalWhatsappBtn');
    const closeModalBtn = $('#closeModal');
    const modalDoneBtn = $('#modalDoneBtn');

    const closeModal = () => {
        if (bookingModal) bookingModal.hidden = true;
    };

    if (closeModalBtn) closeModalBtn.addEventListener('click', closeModal);
    if (modalDoneBtn) modalDoneBtn.addEventListener('click', closeModal);
    if (bookingModal) {
        bookingModal.addEventListener('click', (e) => {
            if (e.target === bookingModal) closeModal();
        });
    }
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && bookingModal && !bookingModal.hidden) closeModal();
    });

    /* Main Booking Form Submission */
    const bookingMessage = $('#bookingMessage');
    const bookingSubmitBtn = $('#bookingSubmitBtn');

    if (bookingForm) {
        bookingForm.addEventListener('submit', (e) => {
            e.preventDefault();
            if (bookingMessage) {
                bookingMessage.textContent = '';
                bookingMessage.className = 'form-message';
            }

            if (!bookingForm.checkValidity()) {
                bookingForm.reportValidity();
                if (bookingMessage) {
                    bookingMessage.textContent = 'Please fill in all required fields marked with *.';
                    bookingMessage.classList.add('error');
                }
                return;
            }

            const data = Object.fromEntries(new FormData(bookingForm).entries());
            if (!/^[0-9]{10}$/.test(data.phone.trim())) {
                if (bookingMessage) {
                    bookingMessage.textContent = 'Please enter a valid 10-digit mobile number.';
                    bookingMessage.classList.add('error');
                }
                $('#customerPhone')?.focus();
                return;
            }

            if (bookingSubmitBtn) bookingSubmitBtn.classList.add('loading');

            (async () => {
                let refId = `MTC-${new Date().getFullYear()}-${Math.floor(1000 + Math.random() * 9000)}`;
                const vehicleLabel = vehicleSelect?.options[vehicleSelect.selectedIndex]?.text || data.vehicle;

                try {
                    const res = await fetch('/api/bookings', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ refId, status: 'Pending', ...data })
                    });
                    if (res.ok) {
                        const saved = await res.json().catch(() => ({}));
                        if (saved.refId) refId = saved.refId;
                    }
                } catch (_) {
                    // Fallback to localStorage below if server is offline
                }

                if (bookingSubmitBtn) bookingSubmitBtn.classList.remove('loading');

                try {
                    const existing = JSON.parse(localStorage.getItem('mtc_bookings') || '[]');
                    existing.unshift({ refId, status: 'Pending', ...data, createdAt: new Date().toISOString() });
                    localStorage.setItem('mtc_bookings', JSON.stringify(existing.slice(0, 50)));
                } catch (_) {
                    // Ignore storage quota issues
                }

                if (modalRefId) modalRefId.textContent = refId;
                if (modalSummary) {
                    modalSummary.innerHTML = `
                        <div class="modal-summary-row"><span>Passenger</span><strong>${escapeHtml(data.customer_name)} (${escapeHtml(data.phone)})</strong></div>
                        <div class="modal-summary-row"><span>Trip Type</span><strong>${escapeHtml(data.trip_type)}</strong></div>
                        <div class="modal-summary-row"><span>Pickup</span><strong>${escapeHtml(data.pickup)}</strong></div>
                        <div class="modal-summary-row"><span>Drop</span><strong>${escapeHtml(data.drop)}</strong></div>
                        <div class="modal-summary-row"><span>Schedule</span><strong>${escapeHtml(data.travel_date)} at ${escapeHtml(data.pickup_time)}</strong></div>
                        <div class="modal-summary-row"><span>Vehicle</span><strong>${escapeHtml(vehicleLabel)} (${escapeHtml(data.passengers)} pax)</strong></div>
                    `;
                }

                const waText = [
                    `*New Taxi Booking Request (${refId})*`,
                    `Name: ${data.customer_name}`,
                    `Phone: ${data.phone}`,
                    `Trip: ${data.trip_type}`,
                    `Pickup: ${data.pickup}`,
                    `Drop: ${data.drop}`,
                    `Date & Time: ${data.travel_date} at ${data.pickup_time}`,
                    `Vehicle: ${vehicleLabel}`,
                    `Passengers: ${data.passengers}`,
                    data.luggage ? `Luggage: ${data.luggage}` : '',
                    data.rental_duration ? `Duration: ${data.rental_duration}` : '',
                    data.special_instructions ? `Notes: ${data.special_instructions}` : ''
                ].filter(Boolean).join('\n');

                if (modalWhatsappBtn) {
                    modalWhatsappBtn.href = `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(waText)}`;
                }

                if (bookingModal) bookingModal.hidden = false;
                if (bookingMessage) {
                    bookingMessage.textContent = `Booking request ${refId} prepared!`;
                    bookingMessage.classList.add('success');
                }
                showToast(`Booking ${refId} ready!`);
                bookingForm.reset();
                if (travelDateInput) travelDateInput.value = today;
                syncLiveTicket();
            })();
        });
    }

    /* Contact Enquiry Form */
    const contactForm = $('#contactForm');
    const contactMessage = $('#contactMessage');

    if (contactForm) {
        contactForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            if (!contactForm.checkValidity()) {
                contactForm.reportValidity();
                return;
            }
            const data = Object.fromEntries(new FormData(contactForm).entries());
            const enqId = `ENQ-${Math.floor(1000 + Math.random() * 9000)}`;

            try {
                await fetch('/api/enquiries', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ id: enqId, ...data })
                });
            } catch (_) {
                // Fallback to localStorage below
            }

            try {
                const enquiries = JSON.parse(localStorage.getItem('mtc_enquiries') || '[]');
                enquiries.unshift({
                    id: enqId,
                    ...data,
                    createdAt: new Date().toISOString()
                });
                localStorage.setItem('mtc_enquiries', JSON.stringify(enquiries.slice(0, 50)));
            } catch (_) {
                // Ignore storage quota issues
            }
            const waText = `*Website Enquiry*\nName: ${data.name}\nContact: ${data.contact}\nMessage: ${data.message}`;
            if (contactMessage) {
                contactMessage.innerHTML = `Thanks ${escapeHtml(data.name)}! <a href="https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(waText)}" target="_blank" rel="noopener" style="text-decoration:underline;color:var(--navy-900)">Click here to send directly on WhatsApp ↗</a>`;
                contactMessage.className = 'form-message success';
            }
            showToast('Enquiry prepared! You can send it via WhatsApp.');
            contactForm.reset();
        });
    }
})();
