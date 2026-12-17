// La pistola "escribe" como un teclado: el cursor debe estar siempre en la casilla del codigo.
const codigo = document.getElementById('codigo');
document.getElementById('modo').addEventListener('change', () => codigo.focus());
document.addEventListener('keydown', (evento) => {
    const escribiendo = evento.target.matches('input, textarea, select');
    if (!escribiendo && evento.key.length === 1 && !evento.ctrlKey && !evento.altKey && !evento.metaKey) {
        codigo.focus();
    }
});
