// Las casillas del tecnico estan repartidas en la hoja: se reconocen por su formulario.
const formTecnico = document.getElementById('f-taller');
const casillas = [...formTecnico.elements].filter((c) => c.type !== 'hidden' && c.name);
const clave = 'borrador ' + location.pathname;
const version = formTecnico.elements.version.value;
let sinGuardar = false;

// Recupera lo escrito si la pagina se recargo al agregar un repuesto o cobro.
const borrador = JSON.parse(sessionStorage.getItem(clave) || 'null');
sessionStorage.removeItem(clave);
if (borrador && borrador.version === version) {
    for (const casilla of casillas) {
        if (casilla.name in borrador.valores) {
            casilla.value = borrador.valores[casilla.name];
            sinGuardar = true;
        }
    }
}

document.addEventListener('input', (evento) => {
    if (evento.target.form === formTecnico) sinGuardar = true;
});
document.addEventListener('submit', (evento) => {
    if (evento.target !== formTecnico && sinGuardar) {
        const valores = Object.fromEntries(casillas.map((c) => [c.name, c.value]));
        sessionStorage.setItem(clave, JSON.stringify({ version, valores }));
    }
});
document.getElementById('imprimir').addEventListener('click', () => {
    if (!sinGuardar || confirm('Hay cambios sin guardar que no saldrán impresos. ¿Imprimir igual?')) {
        window.print();
    }
});
