// Agranda o achica la ficha en pantalla para que se vea completa a lo ancho.
function ajustarFicha() {
    const contenedor = document.querySelector('main');
    const estilo = getComputedStyle(contenedor);
    const libre = contenedor.clientWidth - parseFloat(estilo.paddingLeft) - parseFloat(estilo.paddingRight);
    document.documentElement.style.setProperty('--escala', Math.min(1.28, libre / 756));
}
window.addEventListener('resize', ajustarFicha);
ajustarFicha();
