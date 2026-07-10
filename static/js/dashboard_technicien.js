document.addEventListener('DOMContentLoaded', () => {
    const navButtons = document.querySelectorAll('.tech-nav-btn');
    const panels = document.querySelectorAll('.tech-panel');
    const statCards = document.querySelectorAll('.stat-card-btn');

    const activatePanel = (target) => {
        navButtons.forEach(btn => btn.classList.toggle('active', btn.dataset.target === target));
        panels.forEach(panel => panel.classList.toggle('active', panel.id === `panel-${target}`));
    };

    navButtons.forEach(button => {
        button.addEventListener('click', () => activatePanel(button.dataset.target));
    });

    statCards.forEach(card => {
        card.addEventListener('click', () => activatePanel(card.dataset.target));
    });

    const searchInputs = document.querySelectorAll('.search-input');
    searchInputs.forEach(input => {
        input.addEventListener('input', () => {
            const tableId = input.dataset.table;
            const table = document.getElementById(tableId);
            if (!table) return;
            const value = input.value.trim().toLowerCase();
            Array.from(table.querySelectorAll('tbody tr')).forEach(row => {
                const text = row.textContent.toLowerCase();
                row.style.display = text.includes(value) ? '' : 'none';
            });
        });
    });

    // 1. Polling des notifications technicien
    const notifBadge = document.querySelector('.tech-topbar-meta span:last-child');
    const alertList = document.querySelector('.tech-notif-list');

    const renderNotifications = (notifications) => {
        const unreadCount = notifications.filter(n => !n.lu).length;
        if (notifBadge) {
            notifBadge.innerHTML = `<i class="fa-solid fa-bell"></i> ${unreadCount} non lue(s)`;
        }

        if (alertList) {
            let html = '';
            notifications.slice(0, 5).forEach(notif => {
                html += `
                    <li class="tech-notif-item ${!notif.lu ? 'non-lue' : ''}">
                        <div>
                            <strong>${notif.message.substring(0, 80)}${notif.message.length > 80 ? '...' : ''}</strong>
                            <span>${notif.date}</span>
                        </div>
                    </li>
                `;
            });
            if (notifications.length === 0) {
                html = '<li>Aucune notification récente.</li>';
            }
            alertList.innerHTML = html;
        }
    };

    const fetchNotifications = async () => {
        try {
            const res = await fetch('/dashboard/api/technicien/notifications');
            const data = await res.json();
            if (data.success) {
                renderNotifications(data.notifications);
            }
        } catch (err) {
            console.error('Error fetching technician notifications:', err);
        }
    };

    setInterval(fetchNotifications, 6000);

    // 2. Calendrier des disponibilités technicien
    const disposScript = document.getElementById('techDisposData');
    const calendarCard = document.getElementById('techCalendarCard');

    if (disposScript && calendarCard) {
        const disponibilites = JSON.parse(disposScript.textContent);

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
            calendarCard.innerHTML = '';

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
            calendarCard.appendChild(header);

            // Days of week header
            const daysHead = document.createElement('div');
            daysHead.className = 'cal-days-header';
            daysFR.forEach(d => {
                const cell = document.createElement('div');
                cell.className = 'cal-day-name';
                cell.textContent = d;
                daysHead.appendChild(cell);
            });
            calendarCard.appendChild(daysHead);

            // Grid days
            const daysGrid = document.createElement('div');
            daysGrid.className = 'cal-days-grid';

            const firstDayIndex = new Date(currentYear, currentMonth, 1).getDay();
            const correctedIndex = firstDayIndex === 0 ? 6 : firstDayIndex - 1;
            const daysInMonth = new Date(currentYear, currentMonth + 1, 0).getDate();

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
                
                const numSpan = document.createElement('span');
                numSpan.textContent = d;
                cell.appendChild(numSpan);

                // Check technician slots matching this cell date
                const matchingSlots = disponibilites.filter(c => {
                    const cDate = parseDateString(c.date);
                    if (!cDate) return false;
                    return cDate.getDate() === d && cDate.getMonth() === currentMonth && cDate.getFullYear() === currentYear;
                });

                if (cellDate < today) {
                    cell.classList.add('past-date');
                }

                if (matchingSlots.length > 0) {
                    // Check status of slots
                    const hasFree = matchingSlots.some(s => s.disponible === true || s.disponible === 'true');
                    if (hasFree) {
                        cell.classList.add('has-free-slots');
                    } else {
                        cell.classList.add('has-only-occupied');
                    }

                    cell.addEventListener('click', () => {
                        document.querySelectorAll('.cal-day-cell').forEach(c => c.classList.remove('selected-day'));
                        cell.classList.add('selected-day');
                        showHoursDetail(matchingSlots);
                    });
                } else {
                    cell.classList.add('no-slots');
                }

                daysGrid.appendChild(cell);
            }

            calendarCard.appendChild(daysGrid);

            // Container for hours list details
            const hoursContainer = document.createElement('div');
            hoursContainer.id = 'techHoursDetailsContainer';
            calendarCard.appendChild(hoursContainer);
        }

        function showHoursDetail(slots) {
            const hoursContainer = document.getElementById('techHoursDetailsContainer');
            if (!hoursContainer) return;

            hoursContainer.innerHTML = '';
            
            const title = document.createElement('h4');
            title.style.marginTop = '1.5rem';
            title.textContent = `Détail des créneaux pour le ${slots[0].date} :`;
            hoursContainer.appendChild(title);

            const grid = document.createElement('div');
            grid.className = 'tech-hours-grid';

            slots.forEach(slot => {
                const card = document.createElement('div');
                const isFree = slot.disponible === true || slot.disponible === 'true';
                card.className = `tech-hour-card ${isFree ? 'free' : 'occupied'}`;
                
                const timeSpan = document.createElement('span');
                timeSpan.textContent = slot.heure;
                
                const statusSpan = document.createElement('span');
                statusSpan.className = 'hour-status-label';
                statusSpan.textContent = isFree ? 'Libre' : 'Occupé';

                card.appendChild(timeSpan);
                card.appendChild(statusSpan);
                grid.appendChild(card);
            });

            hoursContainer.appendChild(grid);
        }

        renderCalendar();
    }
});