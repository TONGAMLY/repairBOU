// Ouvrir directement un onglet si précisé dans l'URL (ex: ?tab=rendezvous)
const params = new URLSearchParams(window.location.search);
const tabDemande = params.get('tab');

if (tabDemande) {
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));

    const btnCible = document.querySelector(`.tab-btn[data-tab="${tabDemande}"]`);
    const contentCible = document.getElementById('tab-' + tabDemande);

    if (btnCible && contentCible) {
        btnCible.classList.add('active');
        contentCible.classList.add('active');
    }
}

// Navigation entre onglets
const tabBtns = document.querySelectorAll('.tab-btn');
const tabContents = document.querySelectorAll('.tab-content');

tabBtns.forEach(btn => {
    btn.addEventListener('click', () => {
        tabBtns.forEach(b => b.classList.remove('active'));
        tabContents.forEach(c => c.classList.remove('active'));

        btn.classList.add('active');
        document.getElementById('tab-' + btn.dataset.tab).classList.add('active');
    });
});

// Gestion du calendrier de créneaux
const creneauxScript = document.getElementById('creneauxData');

if (creneauxScript) {
    const creneaux = JSON.parse(creneauxScript.textContent);

    const calendarGrid = document.getElementById('calendarGrid');
    const heuresGrid = document.getElementById('heuresGrid');
    const heuresLabel = document.getElementById('heuresLabel');
    const dateInput = document.getElementById('date_creneau');
    const heureInput = document.getElementById('heure_creneau');

    // Create Calendar UI container inside calendarGrid parent
    const calendarWidgetContainer = document.createElement('div');
    calendarWidgetContainer.className = 'custom-calendar-widget';
    calendarGrid.parentNode.insertBefore(calendarWidgetContainer, calendarGrid);
    calendarGrid.style.display = 'none'; // hide the old calendarGrid

    let navDate = new Date();
    let currentMonth = navDate.getMonth();
    let currentYear = navDate.getFullYear();

    const monthsFR = ['Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin', 'Juillet', 'Août', 'Septembre', 'Octobre', 'Novembre', 'Décembre'];
    const daysFR = ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim'];

    function parseDateString(dateStr) {
        if (!dateStr || typeof dateStr !== 'string') return null;
        if (dateStr.includes('/')) {
            const parts = dateStr.split('/');
            return new Date(parts[2], parts[1] - 1, parts[0]);
        } else if (dateStr.includes('-')) {
            const parts = dateStr.split('-');
            return new Date(parts[0], parts[1] - 1, parts[2]);
        }
        return new Date(dateStr);
    }

    function renderCalendar() {
        calendarWidgetContainer.innerHTML = '';

        // Header controls
        const header = document.createElement('div');
        header.className = 'cal-widget-header';
        
        const prevBtn = document.createElement('button');
        prevBtn.type = 'button';
        prevBtn.className = 'cal-nav-btn';
        prevBtn.innerHTML = '<i class="fa-solid fa-chevron-left"></i>';
        prevBtn.addEventListener('click', () => {
            currentMonth--;
            if (currentMonth < 0) {
                currentMonth = 11;
                currentYear--;
            }
            renderCalendar();
        });

        const nextBtn = document.createElement('button');
        nextBtn.type = 'button';
        nextBtn.className = 'cal-nav-btn';
        nextBtn.innerHTML = '<i class="fa-solid fa-chevron-right"></i>';
        nextBtn.addEventListener('click', () => {
            currentMonth++;
            if (currentMonth > 11) {
                currentMonth = 0;
                currentYear++;
            }
            renderCalendar();
        });

        const title = document.createElement('span');
        title.className = 'cal-widget-title';
        title.textContent = `${monthsFR[currentMonth]} ${currentYear}`;

        header.appendChild(prevBtn);
        header.appendChild(title);
        header.appendChild(nextBtn);
        calendarWidgetContainer.appendChild(header);

        // Days of week header
        const daysHead = document.createElement('div');
        daysHead.className = 'cal-days-header';
        daysFR.forEach(d => {
            const cell = document.createElement('div');
            cell.className = 'cal-day-name';
            cell.textContent = d;
            daysHead.appendChild(cell);
        });
        calendarWidgetContainer.appendChild(daysHead);

        // Grid days
        const daysGrid = document.createElement('div');
        daysGrid.className = 'cal-days-grid';

        const firstDayIndex = new Date(currentYear, currentMonth, 1).getDay(); // Sun=0
        const correctedIndex = firstDayIndex === 0 ? 6 : firstDayIndex - 1; // Mon=0

        const daysInMonth = new Date(currentYear, currentMonth + 1, 0).getDate();

        // Empty cells for shift
        for (let i = 0; i < correctedIndex; i++) {
            const emptyCell = document.createElement('div');
            emptyCell.className = 'cal-day-cell empty';
            daysGrid.appendChild(emptyCell);
        }

        const today = new Date();
        today.setHours(0,0,0,0);

        for (let d = 1; d <= daysInMonth; d++) {
            const cellDate = new Date(currentYear, currentMonth, d);
            const cell = document.createElement('div');
            cell.className = 'cal-day-cell';
            
            const dayNumSpan = document.createElement('span');
            dayNumSpan.className = 'day-num-text';
            dayNumSpan.textContent = d;
            cell.appendChild(dayNumSpan);

            // Match slots
            const slotsForDay = creneaux.filter(c => {
                const cDate = parseDateString(c.date);
                if (!cDate) return false;
                return cDate.getDate() === d && cDate.getMonth() === currentMonth && cDate.getFullYear() === currentYear;
            });

            if (cellDate < today) {
                cell.classList.add('past-date');
            } else if (slotsForDay.length === 0) {
                cell.classList.add('no-slots');
            } else {
                const hasFreeSlots = slotsForDay.some(s => s.disponible);
                if (hasFreeSlots) {
                    cell.classList.add('has-slots');
                    cell.addEventListener('click', () => {
                        document.querySelectorAll('.cal-day-cell').forEach(c => c.classList.remove('selected-day'));
                        cell.classList.add('selected-day');
                        
                        // Set value in form date field (always formatted as YYYY-MM-DD to avoid undefined text)
                        const yyyy = currentYear;
                        const mm = String(currentMonth + 1).padStart(2, '0');
                        const dd = String(d).padStart(2, '0');
                        dateInput.value = `${yyyy}-${mm}-${dd}`;
                        heureInput.value = '';

                        afficherHeures(slotsForDay);
                    });
                } else {
                    cell.classList.add('fully-booked');
                }
            }

            daysGrid.appendChild(cell);
        }

        calendarWidgetContainer.appendChild(daysGrid);
    }

    renderCalendar();

    function afficherHeures(slots) {
        heuresGrid.innerHTML = '';
        heuresLabel.style.display = 'block';

        slots.forEach(c => {
            if (!c.heure) return;
            const heureCard = document.createElement('div');
            heureCard.className = 'heure-card' + (!c.disponible ? ' pris' : '');
            heureCard.textContent = c.heure || '—';

            if (c.disponible) {
                heureCard.addEventListener('click', () => {
                    document.querySelectorAll('.heure-card').forEach(h => h.classList.remove('selected'));
                    heureCard.classList.add('selected');
                    heureInput.value = c.heure;
                });
            }

            heuresGrid.appendChild(heureCard);
        });
    }
}
// Animation des slides de services au scroll
const slides = document.querySelectorAll('.service-slide');

if (slides.length > 0) {
    const observer = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.classList.add('visible');
            }
        });
    }, { threshold: 0.3 });

    slides.forEach(slide => observer.observe(slide));
}

// Sélection du service dans Prendre RDV
const serviceCards = document.querySelectorAll('.service-select-card');
const serviceInput = document.getElementById('service_choisi');

serviceCards.forEach(card => {
    card.addEventListener('click', () => {
        serviceCards.forEach(c => c.classList.remove('selected'));
        card.classList.add('selected');
        if (serviceInput) serviceInput.value = card.dataset.service;
    });
});

// GESTION DES NOTIFICATIONS CLIENT
document.addEventListener('DOMContentLoaded', () => {
    const notifContainer = document.getElementById('client-notif-list-container');
    const markAllReadBtn = document.getElementById('btn-client-marquer-tout-lu');

    function updateHeaderBadge(count) {
        const tabs = document.querySelector('.dash-tabs');
        if (!tabs) return;
        const notifTab = tabs.querySelector('button[data-tab="notifications"]');
        if (notifTab) {
            let badge = notifTab.querySelector('.badge');
            if (count > 0) {
                if (!badge) {
                    badge = document.createElement('span');
                    badge.className = 'badge';
                    notifTab.appendChild(badge);
                }
                badge.textContent = count;
            } else {
                if (badge) badge.remove();
            }
        }
    }

    function markAsRead(notifId, cardElement) {
        fetch(`/dashboard/client/notification/lue/${notifId}`)
            .then(() => {
                if (cardElement) {
                    cardElement.classList.remove('non-lue');
                    const dot = cardElement.querySelector('.btn-client-mark-read');
                    if (dot) dot.remove();
                }
                const remainingUnread = document.querySelectorAll('.notif-card.non-lue').length;
                updateHeaderBadge(remainingUnread);
            })
            .catch(err => console.error('Erreur lors du marquage comme lu:', err));
    }

    function attachNotifEvents() {
        document.querySelectorAll('.notif-text-clickable').forEach(msg => {
            msg.addEventListener('click', (e) => {
                const notifId = msg.dataset.id;
                const card = msg.closest('.notif-card');
                alert(msg.textContent);
                if (card && card.classList.contains('non-lue')) {
                    markAsRead(notifId, card);
                }
            });
        });

        document.querySelectorAll('.btn-client-mark-read').forEach(btn => {
            btn.addEventListener('click', (e) => {
                e.stopPropagation();
                const notifId = btn.dataset.id;
                const card = btn.closest('.notif-card');
                markAsRead(notifId, card);
            });
        });

        document.querySelectorAll('.btn-valider-retrait').forEach(btn => {
            btn.addEventListener('click', (e) => {
                e.stopPropagation();
                const notifId = btn.dataset.id;
                const parentDiv = btn.parentElement;

                btn.disabled = true;
                btn.textContent = 'En cours...';

                fetch(`/dashboard/client/notification/valider/${notifId}`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' }
                })
                .then(res => res.json())
                .then(data => {
                    if (data.success) {
                        parentDiv.innerHTML = `
                            <span style="color:#22c55e; font-weight:bold; font-size:0.85rem;"><i class="fa-solid fa-circle-check"></i> Validé</span>
                            <a href="https://wa.me/?text=Retrait+confirmé" target="_blank" class="btn-whatsapp" title="Partager sur WhatsApp" style="color:#25d366; font-size:1.2rem; padding:0.2rem 0.5rem;">
                                <i class="fa-brands fa-whatsapp"></i>
                            </a>
                        `;
                        const card = document.querySelector(`.notif-card[data-id="${notifId}"]`);
                        if (card) {
                            card.classList.remove('non-lue');
                            const dot = card.querySelector('.btn-client-mark-read');
                            if (dot) dot.remove();
                        }
                        const remainingUnread = document.querySelectorAll('.notif-card.non-lue').length;
                        updateHeaderBadge(remainingUnread);
                    } else {
                        alert("Erreur lors de la validation: " + (data.error || "inconnue"));
                        btn.disabled = false;
                        btn.textContent = 'OK';
                    }
                })
                .catch(err => {
                    console.error('Erreur:', err);
                    btn.disabled = false;
                    btn.textContent = 'OK';
                });
            });
        });
    }

    attachNotifEvents();

    if (markAllReadBtn) {
        markAllReadBtn.addEventListener('click', () => {
            fetch('/dashboard/client/notification/marquer-tout-lu', { method: 'POST' })
                .then(res => res.json())
                .then(data => {
                    if (data.success) {
                        document.querySelectorAll('.notif-card.non-lue').forEach(card => {
                            card.classList.remove('non-lue');
                            const dot = card.querySelector('.btn-client-mark-read');
                            if (dot) dot.remove();
                        });
                        updateHeaderBadge(0);
                        if (markAllReadBtn) markAllReadBtn.remove();
                    }
                })
                .catch(err => console.error('Erreur:', err));
        });
    }

    // Polling toutes les 6 secondes
    setInterval(() => {
        fetch('/dashboard/api/client/notifications')
            .then(res => res.json())
            .then(data => {
                if (data.success && notifContainer) {
                    let html = '';
                    let unreadCount = 0;
                    data.notifications.forEach(notif => {
                        if (!notif.lu) unreadCount++;
                        const isNonLue = !notif.lu ? 'non-lue' : '';
                        const isPret = (notif.type === 'pret-recuperer' || notif.message.toLowerCase().includes('prêt') || notif.message.toLowerCase().includes('pret'));
                        
                        html += `
                        <div class="notif-card ${isNonLue}" data-id="${notif._id}">
                            <i class="fa-solid fa-bell"></i>
                            <div class="notif-content" style="flex:1;">
                                <p class="notif-text-clickable" style="cursor:pointer; margin:0;" data-id="${notif._id}">${notif.message}</p>
                                <span class="notif-date">${notif.date}</span>
                            </div>
                            <div style="display:flex; align-items:center; gap:0.5rem;">
                                ${isPret ? (
                                    !notif.client_valide ? `
                                    <button class="btn-primary btn-sm btn-valider-retrait" data-id="${notif._id}" data-rdv-id="${notif.rdv_id || ''}" style="padding:0.4rem 0.8rem; font-size:0.8rem; background-color:#22c55e; border-color:#22c55e; color:white; border-radius:6px; cursor:pointer;">
                                        OK
                                    </button>
                                    ` : `
                                    <span style="color:#22c55e; font-weight:bold; font-size:0.85rem;"><i class="fa-solid fa-circle-check"></i> Validé</span>
                                    `
                                ) : ''}
                                <a href="https://wa.me/?text=${encodeURIComponent(notif.message)}" target="_blank" class="btn-whatsapp" title="Partager sur WhatsApp" style="color:#25d366; font-size:1.2rem; padding:0.2rem 0.5rem;">
                                    <i class="fa-brands fa-whatsapp"></i>
                                </a>
                                ${!notif.lu ? `
                                <button class="btn-client-mark-read" data-id="${notif._id}" title="Marquer comme lu" style="background:none; border:none; color:var(--accent); cursor:pointer;">
                                    <i class="fa-solid fa-circle" style="font-size:0.7rem;"></i>
                                </button>
                                ` : ''}
                            </div>
                        </div>`;
                    });

                    if (unreadCount === 0 && markAllReadBtn) {
                        markAllReadBtn.remove();
                    }

                    notifContainer.innerHTML = html;
                    updateHeaderBadge(unreadCount);
                    attachNotifEvents();
                }
            })
            .catch(err => console.error('Erreur polling:', err));
    }, 6000);
});