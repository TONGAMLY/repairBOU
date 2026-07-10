document.addEventListener('DOMContentLoaded', () => {
    const buttons = document.querySelectorAll('.sec-nav-btn');
    const panels = document.querySelectorAll('.sec-panel');
    const statCards = document.querySelectorAll('.stat-card-btn');
    const dateInput = document.getElementById('creneau-date');
    const timeInput = document.getElementById('creneau-heure');
    const preview = document.getElementById('creneau-preview');
    const modalOverlay = document.getElementById('detail-modal');
    const modalTitle = document.getElementById('modal-title');
    const modalBody = document.getElementById('modal-body');
    const closeModal = document.getElementById('close-modal');
    const notifModal = document.getElementById('notif-modal');
    const closeNotifModal = document.getElementById('close-notif-modal');
    const notifModalBody = document.getElementById('notif-modal-body');

    // Navigation sidebar
    const activatePanel = (target) => {
        buttons.forEach(btn => btn.classList.toggle('active', btn.getAttribute('data-target') === target));
        panels.forEach(panel => panel.classList.toggle('active', panel.id === `panel-${target}`));
    };

    buttons.forEach(button => {
        button.addEventListener('click', () => activatePanel(button.getAttribute('data-target')));
    });

    statCards.forEach(card => {
        card.addEventListener('click', () => activatePanel(card.getAttribute('data-target')));
    });

    // Filtres et tri des tableaux
    const tableState = new Map();

    const getTableState = (table) => {
        if (!tableState.has(table.id)) {
            tableState.set(table.id, { search: '', status: '', statusColumn: null, sortColumn: null, sortDirection: 1 });
        }
        return tableState.get(table.id);
    };

    const applyTableFilters = (table) => {
        const state = getTableState(table);
        const rows = Array.from(table.querySelectorAll('tbody tr'));
        const searchValue = state.search.trim().toLowerCase();
        rows.forEach(row => {
            const text = row.textContent.toLowerCase();
            const matchesSearch = !searchValue || text.includes(searchValue);
            const matchesStatus = state.statusColumn === null || !state.status ||
                row.cells[state.statusColumn]?.textContent.toLowerCase().includes(state.status.toLowerCase());
            row.style.display = matchesSearch && matchesStatus ? '' : 'none';
        });
    };

    const sortTable = (table, columnIndex) => {
        const state = getTableState(table);
        const tbody = table.querySelector('tbody');
        if (!tbody) return;
        const rows = Array.from(tbody.querySelectorAll('tr')).filter(row => row.cells.length > 1);
        const direction = state.sortColumn === columnIndex ? -state.sortDirection : 1;
        state.sortColumn = columnIndex;
        state.sortDirection = direction;
        rows.sort((a, b) => {
            const aText = (a.cells[columnIndex]?.textContent || '').trim();
            const bText = (b.cells[columnIndex]?.textContent || '').trim();
            return aText.localeCompare(bText, 'fr', { sensitivity: 'base' }) * direction;
        });
        rows.forEach(row => tbody.appendChild(row));
    };

    document.querySelectorAll('.search-input').forEach(input => {
        input.addEventListener('input', () => {
            const table = document.getElementById(input.getAttribute('data-table'));
            if (!table) return;
            getTableState(table).search = input.value;
            applyTableFilters(table);
        });
    });

    document.querySelectorAll('.table-filter').forEach(select => {
        select.addEventListener('change', () => {
            const table = document.getElementById(select.getAttribute('data-table'));
            if (!table) return;
            const state = getTableState(table);
            state.status = select.value;
            state.statusColumn = Number(select.getAttribute('data-column'));
            applyTableFilters(table);
        });
    });

    document.querySelectorAll('th.sortable').forEach(header => {
        header.addEventListener('click', () => {
            const table = header.closest('table');
            if (table) sortTable(table, Number(header.getAttribute('data-column')));
        });
    });

    // Modal détails
    document.querySelectorAll('.detail-btn').forEach(button => {
        button.addEventListener('click', async () => {
            const type = button.getAttribute('data-type');
            const id = button.getAttribute('data-id');
            try {
                const response = await fetch(`/dashboard/secretaire/api/details/${type}/${id}`);
                const data = await response.json();
                if (!response.ok) throw new Error(data.error || 'Erreur');

                const labels = {
                    client: 'Client', telephone: 'Téléphone', email: 'Email',
                    appareil: 'Appareil', service: 'Service', panne: 'Panne',
                    date: 'Date', heure: 'Heure', technicien: 'Technicien',
                    statut: 'Statut', nom: 'Nom', specialite: 'Spécialité',
                    disponibilites: 'Disponibilités', charge: 'Charge',
                    main_oeuvre: "Main d'œuvre", pieces: 'Pièces', total: 'Total',
                    cout: 'Coût estimé', solutions: 'Actions faites', duree: 'Durée'
                };

                modalTitle.textContent = {
                    rdv: 'Détails du rendez-vous',
                    technicien: 'Détails du technicien',
                    facture: 'Détails de la facture',
                    appareil: "Détails de l'appareil",
                    client: 'Détails du client',
                    fiche: 'Fiche de réparation'
                }[type] || 'Détails';

                let html = '<div class="modal-grid">';
                Object.entries(data).forEach(([key, value]) => {
                    if (key === 'type') return;
                    const label = labels[key] || key;
                    const displayValue = Array.isArray(value) ? (value.join(', ') || '—') : (value ?? '—');
                    html += `<div class="modal-item"><strong>${label}</strong><span>${displayValue}</span></div>`;
                });
                html += '</div>';
                modalBody.innerHTML = html;
                modalOverlay.classList.add('active');
            } catch (error) {
                modalTitle.textContent = 'Erreur';
                modalBody.innerHTML = `<p>${error.message}</p>`;
                modalOverlay.classList.add('active');
            }
        });
    });

    closeModal?.addEventListener('click', () => modalOverlay?.classList.remove('active'));
    modalOverlay?.addEventListener('click', (e) => {
        if (e.target === modalOverlay) modalOverlay.classList.remove('active');
    });

    // Imprimer / PDF Fiche
    document.querySelectorAll('.print-fiche-btn').forEach(btn => {
        btn.addEventListener('click', async () => {
            const id = btn.getAttribute('data-id');
            try {
                const response = await fetch(`/dashboard/secretaire/api/details/fiche/${id}`);
                const data = await response.json();
                if (!response.ok) throw new Error(data.error);

                const printWindow = window.open('', '_blank');
                printWindow.document.write(`
                    <html>
                    <head>
                        <title>Fiche de Réparation - repairBOU</title>
                        <style>
                            body { font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; padding: 40px; color: #334155; line-height: 1.5; }
                            .header { border-bottom: 3px solid #0891b2; padding-bottom: 15px; margin-bottom: 30px; display: flex; justify-content: space-between; align-items: center; }
                            .header h1 { color: #0891b2; margin: 0; font-size: 28px; }
                            .header p { margin: 5px 0 0 0; color: #64748b; font-size: 14px; }
                            .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; margin-bottom: 30px; }
                            .item { display: flex; flex-direction: column; border-bottom: 1px solid #f1f5f9; padding-bottom: 8px; }
                            .item label { font-size: 11px; color: #64748b; text-transform: uppercase; font-weight: bold; margin-bottom: 4px; }
                            .item span { font-size: 15px; font-weight: 600; color: #0f172a; }
                            .full { grid-column: span 2; }
                            .footer { border-top: 1px solid #e2e8f0; padding-top: 20px; font-size: 12px; color: #94a3b8; text-align: center; margin-top: 60px; }
                            @media print {
                                body { padding: 0; }
                                .no-print { display: none; }
                            }
                        </style>
                    </head>
                    <body>
                        <div class="header">
                            <div>
                                <h1>repairBOU</h1>
                                <p>Fiche de Réparation Officielle</p>
                            </div>
                            <div style="text-align: right;">
                                <span style="font-weight:bold; color:#0891b2;">Fiche Technique</span>
                            </div>
                        </div>
                        <div class="grid">
                            <div class="item">
                                <label>Client</label>
                                <span>${data.client}</span>
                            </div>
                            <div class="item">
                                <label>Technicien Assigné</label>
                                <span>${data.technicien}</span>
                            </div>
                            <div class="item">
                                <label>Appareil</label>
                                <span>${data.appareil}</span>
                            </div>
                            <div class="item">
                                <label>Date</label>
                                <span>${data.date}</span>
                            </div>
                            <div class="item">
                                <label>Durée de l'intervention</label>
                                <span>${data.duree}</span>
                            </div>
                            <div class="item">
                                <label>Coût estimé</label>
                                <span>${data.cout} FCFA</span>
                            </div>
                            <div class="item full">
                                <label>Panne ou Symptômes signalés</label>
                                <span>${data.panne}</span>
                            </div>
                            <div class="item full">
                                <label>Actions effectuées / Solutions apportées</label>
                                <span>${data.solutions}</span>
                            </div>
                        </div>
                        <div class="footer">
                            <p>repairBOU SaaS - Document officiel généré automatiquement.</p>
                        </div>
                        <script>
                            window.onload = function() {
                                window.print();
                                setTimeout(function() { window.close(); }, 500);
                            }
                        <\/script>
                    </body>
                    </html>
                `);
                printWindow.document.close();
            } catch (err) {
                alert("Erreur lors de l'impression: " + err.message);
            }
        });
    });

    // Modal notifications
    const setupNotifClick = () => {
        document.querySelectorAll('.notif-item').forEach(item => {
            item.addEventListener('click', (e) => {
                if (e.target.closest('.btn') || e.target.closest('button') || e.target.closest('form')) return;
                
                const message = item.dataset.message || '';
                const date = item.dataset.date || '';
                const clientNom = item.dataset.client || '';
                const appareil = item.dataset.appareil || '';
                const panne = item.dataset.panne || '';
                const dateRdv = item.dataset.dateRdv || '';
                const heureRdv = item.dataset.heureRdv || '';

                let html = '<div class="modal-grid">';
                html += `<div class="modal-item"><strong>Message</strong><span>${message}</span></div>`;
                html += `<div class="modal-item"><strong>Date</strong><span>${date}</span></div>`;
                if (clientNom) html += `<div class="modal-item"><strong>Client</strong><span>${clientNom}</span></div>`;
                if (appareil) html += `<div class="modal-item"><strong>Appareil</strong><span>${appareil}</span></div>`;
                if (panne) html += `<div class="modal-item"><strong>Panne</strong><span>${panne}</span></div>`;
                if (dateRdv) html += `<div class="modal-item"><strong>Date RDV</strong><span>${dateRdv} à ${heureRdv}</span></div>`;
                html += '</div>';

                notifModalBody.innerHTML = html;
                notifModal?.classList.add('active');
            });
        });
    };
    setupNotifClick();

    closeNotifModal?.addEventListener('click', () => notifModal?.classList.remove('active'));
    notifModal?.addEventListener('click', (e) => {
        if (e.target === notifModal) notifModal.classList.remove('active');
    });

    // Polling des notifications secrétaire en temps réel
    const badge = document.querySelector('.sec-header-badge');
    const notifList = document.querySelector('.notif-list');

    const renderNotifications = (notifications) => {
        if (!notifList) return;
        const unreadCount = notifications.filter(n => !n.lu).length;
        if (badge) {
            badge.innerHTML = `<i class="fa-solid fa-bell"></i> ${unreadCount} notification(s) non lue(s)`;
        }
        
        let html = '';
        notifications.slice(0, 5).forEach(notif => {
            html += `
                <li class="notif-item ${!notif.lu ? 'non-lue' : ''}"
                    data-message="${notif.message}"
                    data-date="${notif.date}"
                    data-client="${notif.client_nom || ''}"
                    data-appareil="${notif.appareil || ''}"
                    data-panne="${notif.panne || ''}"
                    data-date-rdv="${notif.date_rdv || ''}"
                    data-heure-rdv="${notif.heure_rdv || ''}">
                    <div>
                        <span>${notif.message.substring(0, 60)}${notif.message.length > 60 ? '...' : ''}</span>
                        <small>${notif.date}</small>
                    </div>
                    <div class="notif-actions" style="display:flex; gap:0.5rem; align-items:center;">
                        ${!notif.lu ? `<a href="/dashboard/secretaire/notification/lue/${notif._id}" class="btn btn-sm">Marquer lu</a>` : ''}
                        <form method="post" action="/dashboard/notification/supprimer/${notif._id}" style="display:inline;">
                            <button type="submit" class="btn btn-sm btn-danger">Supprimer</button>
                        </form>
                    </div>
                    ${!notif.lu ? '<span class="notif-dot"></span>' : ''}
                </li>
            `;
        });
        if (notifications.length === 0) {
            html = '<li>Aucune notification récente.</li>';
        }
        notifList.innerHTML = html;
        setupNotifClick();
    };

    const fetchNotifications = async () => {
        try {
            const res = await fetch('/dashboard/api/secretaire/notifications');
            const data = await res.json();
            if (data.success) {
                renderNotifications(data.notifications);
            }
        } catch (err) {
            console.error('Error fetching notifications:', err);
        }
    };

    setInterval(fetchNotifications, 6000);

    // Filtrer l'historique lors du clic sur un créneau (clic calendrier date)
    document.querySelectorAll('.creneau-item').forEach(item => {
        item.style.cursor = 'pointer';
        item.addEventListener('click', () => {
            const dateText = item.querySelector('strong')?.textContent.trim();
            if (!dateText) return;
            
            activatePanel('historique');
            
            const historyRows = document.querySelectorAll('#panel-historique table tbody tr');
            historyRows.forEach(row => {
                if (row.cells.length < 3) return;
                const rowDate = row.cells[2].textContent.trim();
                row.style.display = rowDate === dateText ? '' : 'none';
            });
            
            const kicker = document.querySelector('#panel-historique .sec-kicker');
            if (kicker) {
                kicker.innerHTML = `Historique filtré pour le: <strong>${dateText}</strong> <button class="btn btn-sm btn-info" id="clearHistoryFilter" style="margin-left:10px;">Effacer le filtre</button>`;
                document.getElementById('clearHistoryFilter')?.addEventListener('click', (e) => {
                    e.stopPropagation();
                    historyRows.forEach(row => row.style.display = '');
                    kicker.textContent = 'Historique global';
                });
            }
        });
    });

    // Prévisualisation créneau
    const updatePreview = () => {
        if (!preview || !dateInput || !timeInput) return;
        const dateValue = dateInput.value ? new Date(dateInput.value).toLocaleDateString('fr-FR') : 'une date';
        const timeValue = timeInput.value || 'une heure';
        preview.textContent = `Prévisualisation : créneau prévu le ${dateValue} à ${timeValue}`;
    };

    dateInput?.addEventListener('input', updatePreview);
    timeInput?.addEventListener('input', updatePreview);
});