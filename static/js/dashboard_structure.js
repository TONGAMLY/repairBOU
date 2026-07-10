document.addEventListener('DOMContentLoaded', function () {

    // Navigation sidebar
    const sideBtns = document.querySelectorAll('.side-btn');
    const tabContents = document.querySelectorAll('.tab-content');

    sideBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            tabContents.forEach(c => {
                c.classList.remove('active');
                c.style.display = 'none';
            });
            sideBtns.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const cible = document.getElementById('tab-' + btn.dataset.tab);
            if (cible) {
                cible.style.display = 'block';
                cible.classList.add('active');
            }
        });
    });

    // Gestion cartes -> détail
    const gestionCardsWrap = document.getElementById('gestionCards');
    const gestionCards = document.querySelectorAll('.gestion-card');
    const backBtns = document.querySelectorAll('.btn-back-gestion');

    gestionCards.forEach(card => {
        card.addEventListener('click', () => {
            if (gestionCardsWrap) gestionCardsWrap.style.display = 'none';
            const detail = document.getElementById('detail-' + card.dataset.cible);
            if (detail) detail.style.display = 'block';
        });
    });

    backBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.gestion-detail').forEach(d => d.style.display = 'none');
            if (gestionCardsWrap) gestionCardsWrap.style.display = 'grid';
        });
    });

    // Graphiques communs (réutilisés pour tab-accueil et tab-statistiques)
    const rdvDataScript = document.getElementById('rdvData');

    function buildCharts(canvasJourId, canvasMoisId, rdvList) {
        const couleur = getComputedStyle(document.documentElement)
            .getPropertyValue('--accent').trim() || '#0891b2';

        const palette = [
            couleur,
            couleur + 'CC',
            couleur + '99',
            couleur + '66',
            couleur + '44',
            couleur + '22'
        ];

        function drawDoughnut(canvasId, dataObj, label) {
            const canvas = document.getElementById(canvasId);
            if (!canvas) return;

            const labels = Object.keys(dataObj).length > 0 ? Object.keys(dataObj) : ['Aucune donnée'];
            const data = Object.values(dataObj).length > 0 ? Object.values(dataObj) : [1];
            const couleursSegments = labels.map((_, i) => palette[i % palette.length]);

            new Chart(canvas, {
                type: 'doughnut',
                data: {
                    labels: labels,
                    datasets: [{
                        label: label,
                        data: data,
                        backgroundColor: couleursSegments,
                        borderColor: '#ffffff',
                        borderWidth: 3,
                        hoverOffset: 10
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    cutout: '65%',
                    plugins: {
                        legend: {
                            position: 'bottom',
                            labels: {
                                color: '#64748b',
                                font: { family: 'Inter, sans-serif', size: 11 },
                                padding: 14,
                                usePointStyle: true,
                                pointStyle: 'circle'
                            }
                        },
                        tooltip: {
                            backgroundColor: '#0f172a',
                            padding: 12,
                            borderRadius: 8,
                            titleFont: { size: 13, weight: 'bold', family: 'Outfit, sans-serif' },
                            bodyFont: { size: 12, family: 'Inter, sans-serif' },
                            boxPadding: 6
                        }
                    }
                }
            });
        }

        const parJour = {};
        rdvList.forEach(r => {
            if (r.date) parJour[r.date] = (parJour[r.date] || 0) + 1;
        });
        drawDoughnut(canvasJourId, parJour, 'Rendez-vous par jour');

        const parMois = {};
        rdvList.forEach(r => {
            if (r.date) {
                const parts = r.date.split('/');
                const mois = parts.length === 3 ? parts[1] + '/' + parts[2] : r.date;
                parMois[mois] = (parMois[mois] || 0) + 1;
            }
        });
        drawDoughnut(canvasMoisId, parMois, 'Rendez-vous par mois');
    }

    if (rdvDataScript) {
        let rdvList = [];
        try {
            rdvList = JSON.parse(rdvDataScript.textContent || '[]');
        } catch (error) {
            console.warn('Impossible de lire les données des rendez-vous', error);
        }

        buildCharts('chartJour', 'chartMois', rdvList);
        buildCharts('chartJour2', 'chartMois2', rdvList);
    }
});