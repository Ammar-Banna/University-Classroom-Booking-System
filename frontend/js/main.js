/**
 * main.js — interactive split-image hero on the home page (index.html).
 */
document.addEventListener('DOMContentLoaded', () => {
    const container = document.getElementById('homeInteractive');
    const startButton = document.querySelector('.btn-start');
    const navButtons = document.getElementById('nav-buttons');
    const btnLeft = document.getElementById('btnLeft');
    const btnRight = document.getElementById('btnRight');
    if (!container) return;

    // "Get started" reveals the two navigation buttons.
    startButton.addEventListener('click', () => {
        startButton.classList.add('is-hidden');
        setTimeout(() => navButtons.classList.add('is-visible'), 150);
    });

    // Hovering a button expands its image and dims the other one.
    const reset = () => container.removeAttribute('data-focus');
    btnLeft.addEventListener('mouseenter', () => container.setAttribute('data-focus', 'left'));
    btnRight.addEventListener('mouseenter', () => container.setAttribute('data-focus', 'right'));
    btnLeft.addEventListener('focus', () => container.setAttribute('data-focus', 'left'));
    btnRight.addEventListener('focus', () => container.setAttribute('data-focus', 'right'));
    [btnLeft, btnRight].forEach((btn) => {
        btn.addEventListener('mouseleave', reset);
        btn.addEventListener('blur', reset);
    });
});
