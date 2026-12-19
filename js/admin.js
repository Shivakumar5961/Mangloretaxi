/* ==========================================
   MANGALORE TAXI CORPORATION
   Admin Portal Controller
   ========================================== */

(() => {
    'use strict';

    const AUTH_KEY = 'mtc_admin_authed';
    const TOKEN_KEY = 'mtc_admin_token';
    const BOOKINGS_KEY = 'mtc_bookings';
    const ENQUIRIES_KEY = 'mtc_enquiries';

    const $ = (sel, root = document) => root.querySelector(sel);
    const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

    const escapeHtml = (str) =>
        String(str ?? '').replace(/[&<>"']/g, (ch) => ({
            '&': '&amp;',
            '<': '&lt;',
            '>': '&gt;',
            '"': '&quot;',
            "'": '&#39;'
        }[ch]));

    let toastTimer;
    const showToast = (msg) => {
        const toastEl = $('#toast');
        if (!toastEl) return;
        toastEl.textContent = msg;
        toastEl.classList.add('show');
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => toastEl.classList.remove('show'), 3200);
    };

    const readList = (key) => {
        try {
            return JSON.parse(localStorage.getItem(key) || '[]');
        } catch (_) {
            return [];
        }
    };

    const writeList = (key, data) => {
        localStorage.setItem(key, JSON.stringify(data));
    };

    const loginGate = $('#adminLoginGate');
    const dashboard = $('#adminDashboard');
    const signOutBtn = $('#signOutBtn');

    const setAuthed = (authed, token = '') => {
        if (authed) {
            sessionStorage.setItem(AUTH_KEY, '1');
            if (token) sessionStorage.setItem(TOKEN_KEY, token);
            if (loginGate) loginGate.hidden = true;
            if (dashboard) dashboard.hidden = false;
            renderAll();
        } else {
            sessionStorage.removeItem(AUTH_KEY);
            sessionStorage.removeItem(TOKEN_KEY);
            if (loginGate) loginGate.hidden = false;
            if (dashboard) dashboard.hidden = true;
        }
    };

    const adminFetch = async (url, options = {}) => {
        const token = sessionStorage.getItem(TOKEN_KEY) || '';
        const res = await fetch(url, {
            ...options,
            headers: {
                ...(options.body ? { 'Content-Type': 'application/json' } : {}),
                ...(token ? { Authorization: `Bearer ${token}` } : {}),
                ...(options.headers || {})
            }
        });
        if (res.status === 401) {
            setAuthed(false);
            showToast('Session expired. Please verify Email OTP again.');
            throw new Error('Unauthorized');
        }
        return res;
    };

    if (signOutBtn) {
        signOutBtn.addEventListener('click', () => {
            setAuthed(false);
            showToast('Signed out');
        });
    }

    /* Email OTP Flow */
    const otpProviderPill = $('#otpProviderPill');
    const otpRequestForm = $('#otpRequestForm');
    const otpVerifyForm = $('#otpVerifyForm');
    const adminEmailInput = $('#adminEmailInput');
    const otpSentNote = $('#otpSentNote');
    const otpMessage = $('#otpMessage');
    const otpDigits = $$('.otp-digit');
    const resendOtpBtn = $('#resendOtpBtn');
    const changeEmailBtn = $('#changeEmailBtn');
    let activeOtpEmail = '';
    let resendTimer = null;

    const setOtpMsg = (msg, type = '') => {
        if (!otpMessage) return;
        otpMessage.textContent = msg;
        otpMessage.className = `form-message ${type}`.trim();
    };

    const loadProviderStatus = async () => {
        try {
            const res = await fetch('/api/admin/config-status');
            if (!res.ok) throw new Error('Status unavailable');
            const data = await res.json();
            if (adminEmailInput && data.admin_email && !adminEmailInput.value) {
                adminEmailInput.value = data.admin_email;
            }
            if (otpProviderPill) {
    otpProviderPill.style.display = 'none';
            }else {
                    otpProviderPill.classList.remove('ready');
                    otpProviderPill.innerHTML = `<i class="fa-solid fa-circle-info"></i><span>Local Test Mode (add Brevo or Resend key in .env)</span>`;
                }
            }
        } catch (_) {
            if (otpProviderPill) {
                otpProviderPill.innerHTML = `<i class="fa-solid fa-triangle-exclamation"></i><span>Start server.py to enable Email OTP</span>`;
            }
        }
    };
    loadProviderStatus();

    const startResendCooldown = () => {
        if (!resendOtpBtn) return;
        let left = 30;
        resendOtpBtn.disabled = true;
        resendOtpBtn.textContent = `Resend OTP (${left}s)`;
        clearInterval(resendTimer);
        resendTimer = setInterval(() => {
            left -= 1;
            if (left <= 0) {
                clearInterval(resendTimer);
                resendOtpBtn.disabled = false;
                resendOtpBtn.textContent = 'Resend OTP';
            } else {
                resendOtpBtn.textContent = `Resend OTP (${left}s)`;
            }
        }, 1000);
    };

    const requestOtp = async (email) => {
        setOtpMsg('');
        const sendBtn = $('#sendOtpBtn');
        if (sendBtn) sendBtn.disabled = true;
        try {
            const res = await fetch('/api/admin/send-otp', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ email })
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) {
                setOtpMsg(data.error || 'Failed to send OTP.', 'error');
                return;
            }
            activeOtpEmail = email;
            if (otpRequestForm) otpRequestForm.hidden = true;
            if (otpVerifyForm) otpVerifyForm.hidden = false;
            if (otpSentNote) {
                otpSentNote.textContent = data.dev_otp
                    ? `${data.message} Test OTP: ${data.dev_otp}`
                    : data.message;
            }
            otpDigits.forEach((d) => { d.value = ''; });
            otpDigits[0]?.focus();
            startResendCooldown();
            showToast(data.dev_otp ? `Local Test OTP: ${data.dev_otp}` : 'OTP sent to your email');
        } catch (_) {
            setOtpMsg('Cannot reach OTP server. Make sure server.py is running.', 'error');
        } finally {
            if (sendBtn) sendBtn.disabled = false;
        }
    };

    if (otpRequestForm) {
        otpRequestForm.addEventListener('submit', (e) => {
            e.preventDefault();
            const email = adminEmailInput?.value.trim() || '';
            requestOtp(email);
        });
    }

    if (resendOtpBtn) {
        resendOtpBtn.addEventListener('click', () => {
            if (activeOtpEmail) requestOtp(activeOtpEmail);
        });
    }

    if (changeEmailBtn) {
        changeEmailBtn.addEventListener('click', () => {
            clearInterval(resendTimer);
            if (otpVerifyForm) otpVerifyForm.hidden = true;
            if (otpRequestForm) otpRequestForm.hidden = false;
            setOtpMsg('');
        });
    }

    /* 6-Digit OTP Pad Navigation */
    otpDigits.forEach((input, idx) => {
        input.addEventListener('input', () => {
            input.value = input.value.replace(/\D/g, '').slice(0, 1);
            if (input.value && idx < otpDigits.length - 1) {
                otpDigits[idx + 1].focus();
            }
        });
        input.addEventListener('keydown', (e) => {
            if (e.key === 'Backspace' && !input.value && idx > 0) {
                otpDigits[idx - 1].focus();
            }
        });
        input.addEventListener('paste', (e) => {
            const pasted = (e.clipboardData?.getData('text') || '').replace(/\D/g, '').slice(0, 6);
            if (!pasted) return;
            e.preventDefault();
            pasted.split('').forEach((ch, i) => {
                if (otpDigits[i]) otpDigits[i].value = ch;
            });
            otpDigits[Math.min(pasted.length, 5)]?.focus();
        });
    });

    if (otpVerifyForm) {
        otpVerifyForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            setOtpMsg('');
            const otp = otpDigits.map((d) => d.value).join('');
            if (otp.length !== 6) {
                setOtpMsg('Please enter all 6 digits.', 'error');
                return;
            }
            const verifyBtn = $('#verifyOtpBtn');
            if (verifyBtn) verifyBtn.disabled = true;
            try {
                const res = await fetch('/api/admin/verify-otp', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ email: activeOtpEmail, otp })
                });
                const data = await res.json().catch(() => ({}));
                if (!res.ok) {
                    setOtpMsg(data.error || 'OTP verification failed.', 'error');
                    return;
                }
                setAuthed(true, data.token || '');
                showToast('Email OTP verified! Welcome to Admin Portal.');
            } catch (_) {
                setOtpMsg('Verification request failed.', 'error');
            } finally {
                if (verifyBtn) verifyBtn.disabled = false;
            }
        });
    }

    /* Tabs */
    const tabBtns = $$('.tab-btn');
    const bookingsPanel = $('#bookingsPanel');
    const enquiriesPanel = $('#enquiriesPanel');

    tabBtns.forEach((btn) => {
        btn.addEventListener('click', () => {
            const tab = btn.dataset.tab;
            tabBtns.forEach((b) => b.classList.toggle('active', b === btn));
            if (bookingsPanel) bookingsPanel.hidden = tab !== 'bookings';
            if (enquiriesPanel) enquiriesPanel.hidden = tab !== 'enquiries';
        });
    });

    /* Filters */
    const searchInput = $('#searchInput');
    const statusFilter = $('#statusFilter');
    const vehicleFilter = $('#vehicleFilter');

    const renderKPIs = (bookings, enquiries) => {
        const pending = bookings.filter((b) => (b.status || 'Pending') === 'Pending').length;
        const confirmed = bookings.filter((b) => b.status === 'Confirmed').length;

        if ($('#kpiTotal')) $('#kpiTotal').textContent = String(bookings.length);
        if ($('#kpiPending')) $('#kpiPending').textContent = String(pending);
        if ($('#kpiConfirmed')) $('#kpiConfirmed').textContent = String(confirmed);
        if ($('#kpiEnquiries')) $('#kpiEnquiries').textContent = String(enquiries.length);
    };

    const renderBookings = () => {
        const allBookings = readList(BOOKINGS_KEY);
        const query = (searchInput?.value || '').trim().toLowerCase();
        const statusVal = statusFilter?.value || 'all';
        const vehicleVal = vehicleFilter?.value || 'all';

        const filtered = allBookings.filter((b) => {
            const status = b.status || 'Pending';
            const matchesStatus = statusVal === 'all' || status === statusVal;
            const matchesVehicle = vehicleVal === 'all' || b.vehicle === vehicleVal;
            const haystack = [b.refId, b.customer_name, b.phone, b.pickup, b.drop, b.vehicle, b.trip_type]
                .join(' ')
                .toLowerCase();
            const matchesQuery = !query || haystack.includes(query);
            return matchesStatus && matchesVehicle && matchesQuery;
        });

        const tbody = $('#bookingsTableBody');
        const emptyEl = $('#bookingsEmpty');
        if (!tbody) return;

        if (!filtered.length) {
            tbody.innerHTML = '';
            if (emptyEl) emptyEl.hidden = false;
            return;
        }
        if (emptyEl) emptyEl.hidden = true;

        tbody.innerHTML = filtered.map((b) => {
            const status = b.status || 'Pending';
            const waMsg = `Hello ${b.customer_name}, regarding your Mangalore Taxi Corporation booking (${b.refId}) for ${b.travel_date} at ${b.pickup_time}: `;
            const waUrl = `https://wa.me/91${String(b.phone || '').replace(/\D/g, '')}?text=${encodeURIComponent(waMsg)}`;
            return `
                <tr>
                    <td><span class="ref-badge">${escapeHtml(b.refId)}</span></td>
                    <td>
                        <strong>${escapeHtml(b.customer_name)}</strong>
                        <span class="sub-cell">${escapeHtml(b.phone)}${b.email ? ` • ${escapeHtml(b.email)}` : ''}</span>
                    </td>
                    <td>
                        <strong>${escapeHtml(b.pickup)}</strong>
                        <span class="sub-cell">→ ${escapeHtml(b.drop)} (${escapeHtml(b.trip_type)})</span>
                    </td>
                    <td>
                        <strong>${escapeHtml(b.travel_date)}</strong>
                        <span class="sub-cell">${escapeHtml(b.pickup_time)}</span>
                    </td>
                    <td>
                        <strong>${escapeHtml(b.vehicle)}</strong>
                        <span class="sub-cell">${escapeHtml(b.passengers)} pax${b.luggage ? ` • ${escapeHtml(b.luggage)}` : ''}</span>
                    </td>
                    <td>
                        <select class="status-select" data-ref="${escapeHtml(b.refId)}" data-status="${escapeHtml(status)}" aria-label="Status for ${escapeHtml(b.refId)}">
                            ${['Pending', 'Confirmed', 'Completed', 'Cancelled']
                                .map((s) => `<option value="${s}" ${s === status ? 'selected' : ''}>${s}</option>`)
                                .join('')}
                        </select>
                    </td>
                    <td>
                        <div class="action-group">
                            <a class="icon-btn wa" href="${waUrl}" target="_blank" rel="noopener" title="Message on WhatsApp" aria-label="Message ${escapeHtml(b.customer_name)} on WhatsApp">
                                <i class="fa-brands fa-whatsapp"></i>
                            </a>
                            <button type="button" class="icon-btn del" data-delete-booking="${escapeHtml(b.refId)}" title="Delete booking" aria-label="Delete ${escapeHtml(b.refId)}">
                                <i class="fa-solid fa-trash"></i>
                            </button>
                        </div>
                    </td>
                </tr>
            `;
        }).join('');
    };

    const renderEnquiries = () => {
        const enquiries = readList(ENQUIRIES_KEY);
        const tbody = $('#enquiriesTableBody');
        const emptyEl = $('#enquiriesEmpty');
        if (!tbody) return;

        if (!enquiries.length) {
            tbody.innerHTML = '';
            if (emptyEl) emptyEl.hidden = false;
            return;
        }
        if (emptyEl) emptyEl.hidden = true;

        tbody.innerHTML = enquiries.map((enq) => `
            <tr>
                <td><span class="ref-badge">${escapeHtml(enq.id)}</span></td>
                <td><strong>${escapeHtml(enq.name)}</strong></td>
                <td>${escapeHtml(enq.contact)}</td>
                <td>${escapeHtml(enq.message)}</td>
                <td><span class="sub-cell">${escapeHtml(new Date(enq.createdAt).toLocaleString())}</span></td>
                <td>
                    <button type="button" class="icon-btn del" data-delete-enquiry="${escapeHtml(enq.id)}" title="Delete enquiry" aria-label="Delete enquiry ${escapeHtml(enq.id)}">
                        <i class="fa-solid fa-trash"></i>
                    </button>
                </td>
            </tr>
        `).join('');
    };

    const renderAll = async () => {
        let bookings = readList(BOOKINGS_KEY);
        let enquiries = readList(ENQUIRIES_KEY);

        try {
            const [bRes, eRes] = await Promise.all([
                adminFetch('/api/admin/bookings'),
                adminFetch('/api/admin/enquiries')
            ]);
            if (bRes.ok) {
                const bData = await bRes.json();
                if (Array.isArray(bData.bookings)) {
                    bookings = bData.bookings;
                    writeList(BOOKINGS_KEY, bookings);
                }
            }
            if (eRes.ok) {
                const eData = await eRes.json();
                if (Array.isArray(eData.enquiries)) {
                    enquiries = eData.enquiries;
                    writeList(ENQUIRIES_KEY, enquiries);
                }
            }
        } catch (err) {
            if (err && err.message === 'Unauthorized') return;
        }

        renderKPIs(bookings, enquiries);
        renderBookings();
        renderEnquiries();
    };

    [searchInput, statusFilter, vehicleFilter].filter(Boolean).forEach((el) => {
        el.addEventListener('input', renderBookings);
        el.addEventListener('change', renderBookings);
    });

    /* Status Change & Delete Delegation */
    document.addEventListener('change', async (e) => {
        const select = e.target.closest('.status-select');
        if (!select) return;
        const refId = select.dataset.ref;
        const nextStatus = select.value;
        try {
            const res = await adminFetch(`/api/admin/bookings/${encodeURIComponent(refId)}`, {
                method: 'PATCH',
                body: JSON.stringify({ status: nextStatus })
            });
            if (!res.ok) throw new Error('Update failed');
        } catch (err) {
            if (err && err.message === 'Unauthorized') return;
        }
        const bookings = readList(BOOKINGS_KEY).map((b) =>
            b.refId === refId ? { ...b, status: nextStatus } : b
        );
        writeList(BOOKINGS_KEY, bookings);
        select.dataset.status = nextStatus;
        renderKPIs(bookings, readList(ENQUIRIES_KEY));
        showToast(`Updated ${refId} to ${nextStatus}`);
    });

    document.addEventListener('click', async (e) => {
        const delBooking = e.target.closest('[data-delete-booking]');
        if (delBooking) {
            const refId = delBooking.dataset.deleteBooking;
            try {
                await adminFetch(`/api/admin/bookings/${encodeURIComponent(refId)}`, { method: 'DELETE' });
            } catch (err) {
                if (err && err.message === 'Unauthorized') return;
            }
            const bookings = readList(BOOKINGS_KEY).filter((b) => b.refId !== refId);
            writeList(BOOKINGS_KEY, bookings);
            renderAll();
            showToast(`Deleted booking ${refId}`);
            return;
        }

        const delEnq = e.target.closest('[data-delete-enquiry]');
        if (delEnq) {
            const id = delEnq.dataset.deleteEnquiry;
            try {
                await adminFetch(`/api/admin/enquiries/${encodeURIComponent(id)}`, { method: 'DELETE' });
            } catch (err) {
                if (err && err.message === 'Unauthorized') return;
            }
            const enquiries = readList(ENQUIRIES_KEY).filter((item) => item.id !== id);
            writeList(ENQUIRIES_KEY, enquiries);
            renderAll();
            showToast(`Deleted enquiry ${id}`);
        }
    });

    /* Seed Sample Booking */
    const seedBtn = $('#seedSampleBtn');
    if (seedBtn) {
        seedBtn.addEventListener('click', async () => {
            const sample = {
                refId: `MTC-${new Date().getFullYear()}-4821`,
                status: 'Pending',
                customer_name: 'Karthik Rao',
                phone: '9845012345',
                email: 'karthik@example.com',
                trip_type: 'Airport Pickup and Drop',
                pickup: 'Mangalore Airport (IXE)',
                drop: 'Manipal',
                travel_date: new Date().toISOString().slice(0, 10),
                pickup_time: '09:30',
                vehicle: 'Innova / Innova Crysta',
                passengers: '4',
                luggage: '3 suitcases',
                createdAt: new Date().toISOString()
            };
            try {
                await fetch('/api/bookings', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(sample)
                });
            } catch (_) {
                // Fallback to localStorage below
            }
            const existing = readList(BOOKINGS_KEY);
            existing.unshift(sample);
            writeList(BOOKINGS_KEY, existing);
            renderAll();
            showToast('Sample booking loaded');
        });
    }

    /* Export CSV */
    const exportCsvBtn = $('#exportCsvBtn');
    if (exportCsvBtn) {
        exportCsvBtn.addEventListener('click', () => {
            const bookings = readList(BOOKINGS_KEY);
            if (!bookings.length) {
                showToast('No bookings to export');
                return;
            }
            const headers = ['Ref ID', 'Status', 'Name', 'Phone', 'Email', 'Trip Type', 'Pickup', 'Drop', 'Date', 'Time', 'Vehicle', 'Passengers', 'Luggage'];
            const csvCell = (val) => `"${String(val ?? '').replace(/"/g, '""')}"`;
            const rows = bookings.map((b) => [
                b.refId, b.status || 'Pending', b.customer_name, b.phone, b.email,
                b.trip_type, b.pickup, b.drop, b.travel_date, b.pickup_time,
                b.vehicle, b.passengers, b.luggage
            ].map(csvCell).join(','));

            const blob = new Blob([[headers.join(','), ...rows].join('\n')], { type: 'text/csv;charset=utf-8;' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `mangalore-taxi-bookings-${new Date().toISOString().slice(0, 10)}.csv`;
            a.click();
            URL.revokeObjectURL(url);
            showToast('Exported bookings CSV');
        });
    }

    /* Init */
    setAuthed(
        sessionStorage.getItem(AUTH_KEY) === '1' && Boolean(sessionStorage.getItem(TOKEN_KEY))
    );
})();
