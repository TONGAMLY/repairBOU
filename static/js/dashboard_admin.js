document.addEventListener('DOMContentLoaded', () => {
    // Sidebar Tabs navigation
    const sideBtns = document.querySelectorAll('.side-btn');
    const tabContents = document.querySelectorAll('.tab-content');

    const activateTab = (tabName) => {
        sideBtns.forEach(btn => btn.classList.toggle('active', btn.getAttribute('data-tab') === tabName));
        tabContents.forEach(content => {
            content.classList.toggle('active', content.id === `tab-${tabName}`);
            content.style.display = content.id === `tab-${tabName}` ? 'block' : 'none';
        });
    };

    sideBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            activateTab(btn.getAttribute('data-tab'));
        });
    });

    // Make dashboard cards clickable to jump to filtered views
    const clickableCards = document.querySelectorAll('.clickable-card');
    const filterSelect = document.getElementById('structFilterSelect');
    
    clickableCards.forEach(card => {
        card.addEventListener('click', () => {
            const targetTab = card.getAttribute('data-target-tab');
            const filterValue = card.getAttribute('data-filter');
            activateTab(targetTab);
            if (filterSelect) {
                filterSelect.value = filterValue;
                filterSelect.dispatchEvent(new Event('change'));
            }
        });
    });

    // Structures Table Filters and Search
    const searchInput = document.getElementById('structSearchInput');
    const tableRows = document.querySelectorAll('#structuresTable tbody tr');

    const filterTable = () => {
        const query = searchInput ? searchInput.value.toLowerCase().trim() : '';
        const selectedStatus = filterSelect ? filterSelect.value : '';

        tableRows.forEach(row => {
            if (row.classList.contains('no-data')) return;
            const name = row.cells[1]?.textContent.toLowerCase() || '';
            const status = row.getAttribute('data-statut') || '';

            const matchesQuery = !query || name.includes(query);
            const matchesStatus = !selectedStatus || status === selectedStatus;

            row.style.display = (matchesQuery && matchesStatus) ? '' : 'none';
        });
    };

    if (searchInput) searchInput.addEventListener('input', filterTable);
    if (filterSelect) filterSelect.addEventListener('change', filterTable);

    // Modal Handlers
    const detailsModal = document.getElementById('structDetailsModal');
    const closeDetailsBtn = document.getElementById('closeStructDetailsBtn');
    const detailsBody = document.getElementById('structDetailsBody');

    const addModal = document.getElementById('addStructModal');
    const openAddBtn = document.getElementById('openAddStructBtn');
    const closeAddBtn = document.getElementById('closeAddStructBtn');

    const logModal = document.getElementById('logDetailsModal');
    const closeLogBtn = document.getElementById('closeLogDetailsBtn');
    const logBody = document.getElementById('logDetailsBody');

    const toggleModal = (modal, show) => {
        if (modal) modal.style.display = show ? 'flex' : 'none';
    };

    // AJAX details query
    document.querySelectorAll('.view-details-btn').forEach(btn => {
        btn.addEventListener('click', async () => {
            const id = btn.getAttribute('data-id');
            if (detailsBody) detailsBody.innerHTML = '<p class="loading">Chargement des données...</p>';
            toggleModal(detailsModal, true);

            try {
                const res = await fetch(`/dashboard/admin/api/structure/details/${id}`);
                const data = await res.json();

                if (!res.ok) throw new Error(data.error || 'Erreur lors du chargement');

                detailsBody.innerHTML = `
                    <div class="details-grid">
                        <div class="details-item"><strong>Nom de la Structure</strong><span>${data.nom}</span></div>
                        <div class="details-item"><strong>Adresse</strong><span>${data.adresse}</span></div>
                        <div class="details-item"><strong>Contact</strong><span>${data.contact}</span></div>
                        <div class="details-item"><strong>Email</strong><span>${data.email}</span></div>
                        <div class="details-item"><strong>Nom du Responsable</strong><span>${data.responsable}</span></div>
                        <div class="details-item"><strong>Inscrite le</strong><span>${data.date_inscription}</span></div>
                        <div class="details-item"><strong>Statut</strong><span class="status-badge status-${data.statut}">${data.statut}</span></div>
                        <div class="details-item"><strong>Secrétaires</strong><span>${data.nb_secretaires} employé(s)</span></div>
                        <div class="details-item"><strong>Techniciens</strong><span>${data.nb_techniciens} employé(s)</span></div>
                    </div>
                `;
            } catch (err) {
                if (detailsBody) detailsBody.innerHTML = `<p class="error-msg">${err.message}</p>`;
            }
        });
    });

    closeDetailsBtn?.addEventListener('click', () => toggleModal(detailsModal, false));
    openAddBtn?.addEventListener('click', () => toggleModal(addModal, true));
    closeAddBtn?.addEventListener('click', () => toggleModal(addModal, false));

    // Log detail viewer
    document.querySelectorAll('.view-log-details').forEach(btn => {
        btn.addEventListener('click', () => {
            try {
                const details = JSON.parse(btn.getAttribute('data-details') || '{}');
                logBody.innerHTML = `<pre class="json-render">${JSON.stringify(details, null, 2)}</pre>`;
                toggleModal(logModal, true);
            } catch (e) {
                logBody.innerHTML = `<p>${btn.getAttribute('data-details') || 'Aucune information additionnelle.'}</p>`;
                toggleModal(logModal, true);
            }
        });
    });
    closeLogBtn?.addEventListener('click', () => toggleModal(logModal, false));

    // Global click listener to close modals when clicking backdrop
    window.addEventListener('click', (e) => {
        if (e.target === detailsModal) toggleModal(detailsModal, false);
        if (e.target === addModal) toggleModal(addModal, false);
        if (e.target === logModal) toggleModal(logModal, false);
    });

    // Global Search feature
    const searchGlobalInput = document.getElementById('globalSearchInput');
    const searchGlobalResults = document.getElementById('globalSearchResults');

    if (searchGlobalInput) {
        searchGlobalInput.addEventListener('input', async () => {
            const val = searchGlobalInput.value.trim();
            if (val.length < 2) {
                searchGlobalResults.style.display = 'none';
                return;
            }

            try {
                const res = await fetch(`/dashboard/admin/api/search?q=${encodeURIComponent(val)}`);
                const data = await res.json();

                if (data.results && data.results.length > 0) {
                    let html = '';
                    data.results.forEach(item => {
                        html += `
                            <div class="search-result-item">
                                <div class="result-header">
                                    <span class="result-type">${item.type}</span>
                                    <span class="status-badge status-${item.statut}" style="font-size:0.65rem; padding:0.15rem 0.4rem;">${item.statut}</span>
                                </div>
                                <div class="result-title">${item.title}</div>
                                <div class="result-subtitle">${item.subtitle}</div>
                            </div>
                        `;
                    });
                    searchGlobalResults.innerHTML = html;
                    searchGlobalResults.style.display = 'block';
                } else {
                    searchGlobalResults.innerHTML = '<div class="no-results-item">Aucun résultat trouvé</div>';
                    searchGlobalResults.style.display = 'block';
                }
            } catch (err) {
                console.error('Error during global search:', err);
            }
        });

        // Hide search dropdown when clicking outside
        document.addEventListener('click', (e) => {
            if (e.target !== searchGlobalInput && e.target !== searchGlobalResults) {
                searchGlobalResults.style.display = 'none';
            }
        });
    }

    // Chart.js Modern Graphics
    const structDataScript = document.getElementById('structuresSummaryData');
    if (structDataScript) {
        let summaryList = [];
        try {
            summaryList = JSON.parse(structDataScript.textContent || '[]');
        } catch (e) {
            console.error('Error parsing structures data', e);
        }

        // 1. Doughnut chart for structure statuses
        const statuses = { 'actif': 0, 'En attente': 0, 'suspendu': 0, 'refusé': 0 };
        summaryList.forEach(s => {
            if (statuses[s.statut] !== undefined) {
                statuses[s.statut]++;
            } else {
                statuses['actif']++; // fallback
            }
        });

        const statusCtx = document.getElementById('structuresStatusChart');
        if (statusCtx) {
            new Chart(statusCtx, {
                type: 'doughnut',
                data: {
                    labels: ['Actives', 'En attente', 'Suspendues', 'Refusées'],
                    datasets: [{
                        data: [statuses['actif'], statuses['En attente'], statuses['suspendu'], statuses['refusé']],
                        backgroundColor: ['#22c55e', '#eab308', '#f97316', '#ef4444'],
                        borderWidth: 0,
                        hoverOffset: 4
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: 'bottom', labels: { boxWidth: 12, font: { family: 'Outfit, sans-serif' } } }
                    },
                    cutout: '70%'
                }
            });
        }

        // 2. Smooth line chart for registrations evolution
        // Parse registration months
        const regMonths = {};
        summaryList.forEach(s => {
            if (s.dateCreation && s.dateCreation.includes('/')) {
                const parts = s.dateCreation.split('/');
                if (parts.length >= 3) {
                    const monthYear = parts[1] + '/' + parts[2].split(' ')[0];
                    regMonths[monthYear] = (regMonths[monthYear] || 0) + 1;
                }
            }
        });

        const labels = Object.keys(regMonths).sort();
        const dataValues = labels.map(l => regMonths[l]);

        const evolutionCtx = document.getElementById('platformEvolutionChart');
        if (evolutionCtx) {
            new Chart(evolutionCtx, {
                type: 'line',
                data: {
                    labels: labels.length > 0 ? labels : ['Aucune inscription'],
                    datasets: [{
                        label: 'Inscriptions',
                        data: dataValues.length > 0 ? dataValues : [0],
                        borderColor: '#0891b2',
                        backgroundColor: 'rgba(8, 145, 178, 0.1)',
                        borderWidth: 3,
                        tension: 0.4,
                        fill: true,
                        pointBackgroundColor: '#fff',
                        pointBorderColor: '#0891b2',
                        pointRadius: 5
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: false }
                    },
                    scales: {
                        y: { beginAtZero: true, ticks: { stepSize: 1 } },
                        x: { grid: { display: false } }
                    }
                }
            });
        }
    }
});
