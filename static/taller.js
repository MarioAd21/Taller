// Avisa si se va a perder texto del tecnico al usar otro formulario de la pagina.
const formTecnico = document.querySelector('form[action$="/taller"]');
let sinGuardar = false;
formTecnico.addEventListener('input', () => { sinGuardar = true; });
document.addEventListener('submit', (evento) => {
    if (evento.target !== formTecnico && sinGuardar &&
        !confirm('Hay cambios del técnico sin guardar y se perderán. ¿Continuar?')) {
        evento.preventDefault();
    }
});
