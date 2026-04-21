function trans() {
    const startButton = document.querySelector('.btn-start');
    const navButtonsDiv = document.getElementById('nav-buttons');

    if (startButton && navButtonsDiv) {
        startButton.style.opacity = '0';
        startButton.style.visibility = 'hidden';
        
        setTimeout(() => {
            navButtonsDiv.style.opacity = '1';
            navButtonsDiv.style.visibility = 'visible';
            navButtonsDiv.style.gap = '5%';
        }, 150);
    }
}

const leftImg = document.getElementById('leftImg');
    const rightImg = document.getElementById('rightImg');
    const btnLeft = document.getElementById('btnLeft');
    const btnRight = document.getElementById('btnRight');
    const container = document.getElementById('homeInteractive');

    btnLeft.addEventListener('mouseenter', () => {
      leftImg.style.clipPath = 'polygon(0 0, 105% 0, 100% 100%, 0 100%)';
      rightImg.style.clipPath = 'polygon(105% 0, 105% 0, 100% 100%, 100% 100%)';
      container.style.transform = 'scale(1.02)';

      leftImg.style.filter = 'brightness(1.0) contrast(1.0)';
      rightImg.style.filter = 'brightness(0.5) contrast(0.5)';
      leftImg.style.boxShadow = 'inset -20px 0 50px rgba(0,0,0,0.3)';
    });

    btnLeft.addEventListener('mouseleave', () => {
      leftImg.style.clipPath = 'polygon(0 0, 55% 0, 45% 100%, 0 100%)';
      rightImg.style.clipPath = 'polygon(55% 0, 100% 0, 100% 100%, 45% 100%)';
      container.style.transform = 'scale(1)';

      leftImg.style.filter = 'brightness(0.9) contrast(0.9)';
      rightImg.style.filter = 'brightness(0.9) contrast(0.9)';
      leftImg.style.boxShadow = 'none';
    });

    btnRight.addEventListener('mouseenter', () => {
      rightImg.style.clipPath = 'polygon(0 0, 100% 0, 100% 100%, -5% 100%)';
      leftImg.style.clipPath = 'polygon(0 0, 0 0, -5% 100%, -5% 100%)';
      container.style.transform = 'scale(1.02)';

      rightImg.style.filter = 'brightness(1.0) contrast(1.0)';
      leftImg.style.filter = 'brightness(0.5) contrast(0.5)';
      rightImg.style.boxShadow = 'inset 20px 0 50px rgba(0,0,0,0.3)';
    });

    btnRight.addEventListener('mouseleave', () => {
      leftImg.style.clipPath = 'polygon(0 0, 55% 0, 45% 100%, 0 100%)';
      rightImg.style.clipPath = 'polygon(55% 0, 100% 0, 100% 100%, 45% 100%)';
      container.style.transform = 'scale(1)';

      leftImg.style.filter = 'brightness(0.9) contrast(0.9)';
      rightImg.style.filter = 'brightness(0.9) contrast(0.9)';
      leftImg.style.boxShadow = 'none';
      rightImg.style.boxShadow = 'none';
    });