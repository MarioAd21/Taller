// Al escribir un RUT ya registrado, completa los datos del cliente.
const campoRut = document.getElementById('rut');
const aviso = document.getElementById('aviso_cliente');

// El RUT tambien aparece en el recuadro superior, como en el papel.
const copiaRut = document.getElementById('rut_copia');
campoRut.addEventListener('input', () => { copiaRut.textContent = campoRut.value; });

campoRut.addEventListener('change', async () => {
    aviso.hidden = true;
    const rut = campoRut.value.trim();
    if (!rut) return;

    const res = await fetch(`/api/cliente/${encodeURIComponent(rut)}`);
    // Si mientras tanto se escribio otro RUT, esta respuesta ya no sirve.
    if (!res.ok || campoRut.value.trim() !== rut) return;

    const cliente = await res.json();
    for (const [nombre, valor] of Object.entries(cliente)) {
        const campo = document.getElementById(nombre);
        if (campo) campo.value = valor || '';
    }
    aviso.textContent = 'Cliente ya registrado: revise que sus datos sigan vigentes.';
    aviso.hidden = false;
});

// Quien recibe aparece tambien sobre la firma del concesionario.
const receptor = document.getElementById('recepcionista');
const firma = document.getElementById('firma_receptor');
receptor.addEventListener('change', () => { firma.textContent = receptor.value; });

// Evita guardar dos veces por un doble clic.
const boton = document.getElementById('btn_guardar');
document.getElementById('form_orden').addEventListener('submit', () => {
    boton.disabled = true;
});
window.addEventListener('pageshow', () => { boton.disabled = false; });
