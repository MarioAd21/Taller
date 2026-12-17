// Al pulsar una miniatura se muestra en grande.
document.querySelector('.miniaturas').addEventListener('click', (evento) => {
    const enlace = evento.target.closest('a');
    if (!enlace) return;
    evento.preventDefault();
    document.getElementById('foto-grande').src = enlace.href;
});
