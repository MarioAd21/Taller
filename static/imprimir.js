// Abre la impresion al guardar una orden nueva, cuando las imagenes ya cargaron.
window.addEventListener('load', () => {
    // Quita "?nueva=1" para que recargar la pagina no vuelva a imprimir.
    history.replaceState(null, '', location.pathname);
    window.print();
});
