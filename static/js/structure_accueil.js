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