// --- INICIALIZAR SELECT2 (Buscador de Artefactos) ---
$(document).ready(function() {
    $('.buscador-artefacto').select2({
        placeholder: "Seleccione",
        allowClear: true,
        language: {
            noResults: function() { return "No se encontraron resultados"; }
        }
    });
});

document.addEventListener('DOMContentLoaded', () => {

    // --- 0. VALIDACIONES DE ENTRADA ---
    const rutInput = document.getElementById("c_rut");
    const nombreInput = document.getElementById("nombre");
    const celularInput = document.getElementById("celular");
    const domicilioInput = document.getElementById("domicilio");

    // Validador de Rut
    const validarRut = (rut) => {
        if (!rut || typeof rut !== 'string') return false;

        // Limpiar puntos, guiones y espacios
        const rutLimpio = rut.replace(/[^0-9kK]/g, '').toUpperCase();

        if (rutLimpio.length < 2 || rutLimpio.length > 9) return false;

        const cuerpo = rutLimpio.slice(0, -1);
        const dvIngresado = rutLimpio.slice(-1);

        if (!/^\d+$/.test(cuerpo)) return false;

        let suma = 0;
        let multiplicador = 2;

        for (let i = cuerpo.length - 1; i >= 0; i--) {
            suma += parseInt(cuerpo.charAt(i), 10) * multiplicador;
            multiplicador = multiplicador === 7 ? 2 : multiplicador + 1;
        }

        const resto = suma % 11;
        const dvCalculadoNum = 11 - resto;

        let dvEsperado = '';
        if (dvCalculadoNum === 11) dvEsperado = '0';
        else if (dvCalculadoNum === 10) dvEsperado = 'K';
        else dvEsperado = dvCalculadoNum.toString();

        return dvEsperado === dvIngresado;
    };

    // 1. RUT: Máximo 10 caracteres, solo números y letra K
    if (rutInput) {
        rutInput.setAttribute("maxlength", "10");
        rutInput.addEventListener("keypress", function(e) {
            if (e.key === "Backspace" || e.key === "Tab" || e.key === "ArrowLeft" || e.key === "ArrowRight" || e.key === "Enter") {
                return;
            }
            const esNumero = (e.key >= "0" && e.key <= "9");
            const esLetraK = (e.key === "k" || e.key === "K");

            if (!esNumero && !esLetraK) {
                e.preventDefault();
            }
        });
        
        rutInput.addEventListener("input", function() {
            this.value = this.value.replace(/[^0-9kK]/g, '').slice(0, 10);
            
            // Indicador visual en tiempo real (Verde si es válido, Rojo si está mal escrito)
            const valorActual = this.value.trim();
            if (valorActual === "") {
                this.style.borderColor = ""; // Neutro si está vacío
                this.classList.remove('campo-error', 'campo-valido');
            } else if (validarRut(valorActual)) {
                this.style.borderColor = "#28a745"; // Verde éxito
                this.classList.remove('campo-error');
                this.classList.add('campo-valido');
            } else {
                this.style.borderColor = "#dc3545"; // Rojo error
                this.classList.remove('campo-valido');
                this.classList.add('campo-error');
            }
        });
    }

    // 3. CELULAR: Máximo 9 números y solo dígitos
    if (celularInput) {
        celularInput.setAttribute("maxlength", "9");
        celularInput.addEventListener("keypress", function(e) {
            if (e.key < "0" || e.key > "9") {
                if (e.key !== "Backspace" && e.key !== "Tab" && e.key !== "ArrowLeft" && e.key !== "ArrowRight") {
                    e.preventDefault();
                }
            }
        });
        celularInput.addEventListener("input", function() {
            this.value = this.value.replace(/\D/g, '').slice(0, 9);
        });
    }

    // 4. DOMICILIO: No permitir números
    if (domicilioInput) {
        domicilioInput.addEventListener("keypress", function(e) {
            if (e.key >= "0" && e.key <= "9") {
                e.preventDefault();
            }
        });
        domicilioInput.addEventListener("input", function() {
            this.value = this.value.replace(/[0-9]/g, '');
        });
    }

    // --- 1. FUNCIONES DE APOYO Y FORMATEO ---
    const actualizarNumeroOrdenDisplay = (num) => {
        const display = document.getElementById('numero_orden_display');
        if (!display) return;
        
        const numFormateado = String(num).padStart(5, '0');
        display.textContent = numFormateado;
        display.dataset.numero = num;
    };

    const mostrarBotonesImpresion = () => {
        const btnImp = document.getElementById('btn_imprimir');
        const btnPdf = document.getElementById('btn_pdf');
        
        if (btnImp && btnPdf) {
            btnImp.classList.remove('btn-oculto');
            btnPdf.classList.remove('btn-oculto');
            btnImp.style.display = 'inline-block';
            btnPdf.style.display = 'inline-block';
        }
    };

    const formatearRut = (rut) => {
        let valor = rut.replace(/[^0-9kK]/g, '');
        if (valor.length <= 1) return valor;
        
        let dv = valor.slice(-1).toUpperCase();
        let cuerpo = valor.slice(0, -1);
        cuerpo = cuerpo.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
        
        return `${cuerpo}-${dv}`;
    };

    const formatearTelefono = (numero) => {
        let valor = numero.replace(/\D/g, '');
        if (valor.length === 9) {
            return valor.replace(/^(\d{1})(\d{4})(\d{4})$/, "$1 $2 $3");
        }
        return numero;
    };

    // Listeners de Formateo Automático
    ['c_rut', 'buscar_rut'].forEach(id => {
        const input = document.getElementById(id);
        if (input) {
            input.addEventListener('blur', (e) => {
                if (e.target.value) {
                    e.target.value = formatearRut(e.target.value);
                    // Actualizar color al salir del input
                    if (validarRut(e.target.value)) {
                        e.target.style.borderColor = "#28a745";
                        e.target.classList.remove('campo-error');
                    } else {
                        e.target.style.borderColor = "#dc3545";
                        e.target.classList.add('campo-error');
                    }
                } else {
                    e.target.style.borderColor = "";
                    e.target.classList.remove('campo-error');
                }
            });
        }
    });

    ['celular', 'telefono'].forEach(id => {
        const input = document.getElementById(id);
        if (input) {
            input.addEventListener('blur', (e) => {
                if (e.target.value) e.target.value = formatearTelefono(e.target.value);
            });
        }
    });

    // --- 2. CONFIGURACIÓN INICIAL ---
    const inicializarFormulario = () => {
        const hoy = new Date();
        const aaaa = hoy.getFullYear();
        const mm = String(hoy.getMonth() + 1).padStart(2, '0');
        const dd = String(hoy.getDate()).padStart(2, '0');
        
        const campoFecha = document.getElementById('fecha_solicitud');
        if (campoFecha) {
            campoFecha.value = `${aaaa}-${mm}-${dd}`;
        }

        const ultimoOrden = localStorage.getItem('ultimo_numero_orden') || 0;
        actualizarNumeroOrdenDisplay(parseInt(ultimoOrden) + 1);
    };

    // --- 3. EVENT LISTENERS ---

    // Guardar Orden y Validación (Abre el Modal)
    document.getElementById('btn_guardar')?.addEventListener('click', () => {
        const display = document.getElementById('numero_orden_display');
        if (!display) return;
        
        // NOTA: 'c_rut' ya NO está en esta lista, por lo que pasa a ser completamente opcional
        const camposRequeridos = [
            { id: 'nombre', nombre: 'NOMBRE' },
            { id: 'celular', nombre: 'CELULAR' },
            { id: 'domicilio', nombre: 'DOMICILIO / CALLE' },
            { id: 'numero', nombre: 'Nº' },
            { id: 'comuna', nombre: 'COMUNA' },
            { id: 'producto', nombre: 'TIPO DE ARTEFACTO' },
            { id: 'numero_serie', nombre: 'Nº DE SERIE' },
            { id: 'reclamo_cliente', nombre: 'FALLA DECLARADA' }
        ];

        let faltan = [];

        camposRequeridos.forEach(campo => {
            const elemento = document.getElementById(campo.id);
            if (!elemento || !elemento.value || !elemento.value.trim()) {
                faltan.push(campo.nombre);
                if(elemento) {
                    elemento.classList.add('campo-error');
                    if(campo.id === 'producto') {
                        $(elemento).next('.select2-container').find('.select2-selection').addClass('campo-error');
                    }
                }
            } else {
                if(elemento) {
                    elemento.classList.remove('campo-error'); 
                    if(campo.id === 'producto') {
                        $(elemento).next('.select2-container').find('.select2-selection').removeClass('campo-error');
                    }
                }
            }
        });

        // 1. Validar campos obligatorios vacíos primero
        if (faltan.length > 0) {
            return;
        }

        // 2. VALIDACIÓN CONDICIONAL DEL RUT: Solo se revisa si el usuario escribió algo
        const rutElemento = document.getElementById('c_rut');
        const rutValor = rutElemento ? rutElemento.value.trim() : '';
        
        if (rutValor !== '' && !validarRut(rutValor)) {
            if (rutElemento) {
                rutElemento.style.borderColor = "#dc3545";
                rutElemento.classList.add('campo-error');
            }
            return; // Detiene el guardado si escribió un RUT falso
        }

        const numOrdenActual = parseInt(display.dataset.numero);

        const datos = {
            numero_orden: numOrdenActual,
            rut: rutElemento ? rutElemento.value.trim() : '',
            nombre: document.getElementById('nombre')?.value.trim() || '',
            telefono: document.getElementById('telefono')?.value.trim() || '',
            celular: document.getElementById('celular')?.value.trim() || '',
            domicilio: document.getElementById('domicilio')?.value.trim() || '',
            numero: document.getElementById('numero')?.value.trim() || '',
            depto: document.getElementById('depto')?.value.trim() || '',
            block: document.getElementById('block')?.value.trim() || '',
            comuna: document.getElementById('comuna')?.value.trim() || '',
            ciudad: document.getElementById('ciudad')?.value.trim() || '',
            fecha_solicitud: document.getElementById('fecha_solicitud')?.value || '',
            producto: document.getElementById('producto')?.value.trim() || '',
            nombre_artefacto: document.getElementById('nombre_artefacto')?.value.trim() || '',
            numero_serie: document.getElementById('numero_serie')?.value.trim() || '',
            boleta_numero: document.getElementById('boleta_numero')?.value.trim() || '',
            reclamo_cliente: document.getElementById('reclamo_cliente')?.value.trim() || ''
        };

        // Renderizado del Modal
        document.getElementById('contenido_resumen').innerHTML = `
            <style>
                .boleta-preview {
                    background-color: #ffffff;
                    padding: 10px;
                }
                .boleta-preview .bg-oscuro, 
                .boleta-preview tr.bg-oscuro, 
                .boleta-preview tr.bg-oscuro td, 
                .boleta-preview td.bg-oscuro {
                    background-color: #4a4a4a !important; 
                    color: #ffffff !important;
                    -webkit-print-color-adjust: exact; 
                    print-color-adjust: exact;
                }
                .boleta-preview table.bordeada {
                    border-collapse: collapse !important;
                    margin-bottom: 5px !important;
                    width: 100%;
                }
                .boleta-preview table.bordeada td {
                    border: 1px solid #333 !important;
                }
                .boleta-preview table.layout-header {
                    border: none !important;
                    width: 100%;
                    margin-bottom: 10px !important;
                }
                .boleta-preview table.layout-header > tbody > tr > td {
                    border: none !important;
                }
                /* Corrección de logos */
                .marcas-preview img { 
                    height: 14px; 
                    margin: 2px 4px; 
                }
                .info-empresa-preview {
                    display: flex;
                    align-items: center;
                    margin-top: 4px;
                }
                .logo-empresa-preview {
                    max-width: 45px;
                    margin-right: 8px;
                }
                /* Corrección de Firmas inferiores */
                .terminos-modal {
                    font-size: 7px;
                    text-align: justify;
                    margin-top: 10px;
                    line-height: 1.2;
                }
                .firmas-modal {
                    display: flex;
                    justify-content: space-between;
                    margin-top: 35px;
                    font-size: 9px;
                    text-align: center;
                }
                .firmas-modal div {
                    border-top: 1px solid #000;
                    width: 22%;
                    padding-top: 4px;
                }
            </style>
            
            <div class="boleta-preview">
                <table class="layout-header">
                    <tr>
                        <td style="width: 40%; vertical-align: top; padding-right: 5px;">
                            <div class="marcas-preview">
                                <img src="static/logos/Electrolux_logo.png" alt="Electrolux">
                                <img src="static/logos/Oster_logo.png" alt="Oster">
                                <img src="static/logos/Ursus Trotter_Logo.png" alt="Ursus">
                                <img src="static/logos/Mademsa_logo.png" alt="Mademsa">
                                <img src="static/logos/Fensa_logo.png" alt="Fensa">
                                <b style="font-size:8px; font-style:italic;">MULTI MARCAS</b>
                            </div>
                            <b style="font-size: 11px; display:block; text-align:center; margin-top:2px;">CENTRAL REPUESTOS VILLALOBOS SpA</b>
                            <div class="info-empresa-preview">
                                <img src="static/logos/logo.png" alt="Logo" class="logo-empresa-preview">
                                <div>
                                    <span style="font-size: 9px; font-weight:bold;">R.U.T.: 77.078.841-2</span><br>
                                    <span style="font-size: 8px;">VENTA DE REPUESTOS DE LINEA BLANCA</span><br>
                                    <span style="font-size: 8px;">SERVICIO TECNICO DE ELECTRODOMESTICOS</span><br>
                                    <span style="font-size: 8px;">Miraflores N° 981 - Local 2 - Temuco</span><br>
                                    <span style="font-size: 8px;">Celular: 9 9628 7333 | Whatsapp: +56 95992 8846</span><br>
                                    <span style="font-size: 8px;">Telefono Fijo: 452 73 65 73</span>
                                </div>
                            </div>
                        </td>
                        <td style="width: 20%; vertical-align: middle; text-align: center; padding: 0 5px;">
                            <div style="font-size: 10px; font-weight: bold; color: #333; margin-bottom: 2px;">ORDEN DE TRABAJO</div>
                            <div class="num-rojo" style="font-size: 22px; font-weight: bold; color: #d9534f; white-space: nowrap;">Nº ${String(numOrdenActual).padStart(5, '0')}</div>
                        </td>
                        <td style="width: 40%; vertical-align: top;">
                            <div style="font-size: 8px; font-weight: bold; text-align: center; margin-bottom: 4px;">
                                PRESUPUESTO - CONTRATO SERVICIOS<br>Y RECIBO DE REPARACION
                            </div>
                            <table class="bordeada">
                                <tr class="bg-oscuro">
                                    <td style="width:40%; text-align:center; padding: 2px 4px;">STATUS</td>
                                    <td style="width:60%; text-align:center; padding: 2px 4px;">FECHA</td>
                                </tr>
                                <tr>
                                    <td class="txt-center" style="font-weight:bold; font-size:9px; height: 16px; vertical-align: middle;">RECEPCIÓN</td>
                                    <td class="txt-center" style="font-size:9px; height: 16px; vertical-align: middle;">${datos.fecha_solicitud || ''}</td>
                                </tr>
                                <tr><td style="height:16px;"></td><td></td></tr>
                                <tr><td style="height:16px;"></td><td></td></tr>
                                <tr><td style="height:16px;"></td><td></td></tr>
                            </table>
                        </td>
                    </tr>
                </table>

                <table class="bordeada">
                    <tr class="bg-oscuro">
                        <td style="width: 25%;">R. U. T.</td>
                        <td style="width: 50%;">SEÑOR(A)</td>
                        <td style="width: 25%;">CELULAR</td>
                    </tr>
                    <tr>
                        <td class="val txt-center">${datos.rut || ''}</td>
                        <td class="val txt-center">${datos.nombre || ''}</td>
                        <td class="val txt-center">${datos.celular || ''}</td>
                    </tr>
                </table>

                <table class="bordeada">
                    <tr class="bg-oscuro">
                        <td style="width: 40%;">DOMICILIO</td>
                        <td style="width: 12%;">Nº</td>
                        <td style="width: 12%;">DEPTO.</td>
                        <td style="width: 12%;">BLOCK</td>
                        <td style="width: 24%;">FONO</td>
                    </tr>
                    <tr>
                        <td class="val txt-center">${datos.domicilio || ''}</td>
                        <td class="val txt-center">${datos.numero || ''}</td>
                        <td class="val txt-center">${datos.depto || ''}</td>
                        <td class="val txt-center">${datos.block || ''}</td>
                        <td class="val txt-center">${datos.telefono || ''}</td>
                    </tr>
                </table>

                <table class="bordeada">
                    <tr class="bg-oscuro">
                        <td style="width: 50%;">COMUNA</td>
                        <td style="width: 50%;">CIUDAD</td>
                    </tr>
                    <tr>
                        <td class="val txt-center">${datos.comuna || ''}</td>
                        <td class="val txt-center">${datos.ciudad || ''}</td>
                    </tr>
                </table>

                <table class="bordeada">
                    <tr class="bg-oscuro">
                        <td style="width: 18%;">PRODUCTO</td>
                        <td style="width: 52%;">NOMBRE ARTEFACTO</td>
                        <td style="width: 30%;">Nº DE SERIE</td>
                    </tr>
                    <tr>
                        <td class="val txt-center">${datos.producto || ''}</td>
                        <td class="val txt-center">${datos.nombre_artefacto || ''}</td>
                        <td class="val txt-center">${datos.numero_serie || ''}</td>
                    </tr>
                </table>

                <table class="bordeada">
                    <tr>
                        <td class="bg-oscuro" style="width: 18%; font-weight: bold; padding: 2px 6px; text-align: left; vertical-align: middle;">RECLAMO DEL CLIENTE</td>
                        <td class="val" style="width: 52%; height: 18px; padding: 2px 4px; vertical-align: middle;">${datos.reclamo_cliente || ''}</td>
                        <td class="bg-oscuro" style="width: 15%; font-weight: bold; padding: 2px 4px; text-align: center; vertical-align: middle;">BOLETA / FACTURA</td>
                        <td class="val" style="width: 15%; height: 18px; padding: 2px 4px; vertical-align: middle; text-align: center;">${datos.boleta_numero || ''}</td>
                    </tr>
                    <tr>
                        <td class="bg-oscuro" style="font-weight: bold; padding: 2px 6px; text-align: left; vertical-align: middle;">DIAGNOSTICO TECNICO</td>
                        <td colspan="3" class="val" style="height: 18px; padding: 2px 4px; vertical-align: middle;"></td>
                    </tr>
                    <tr>
                        <td class="bg-oscuro" style="font-weight: bold; padding: 2px 6px; text-align: left; vertical-align: middle;">SOLUCION</td>
                        <td colspan="3" class="val" style="height: 18px; padding: 2px 4px; vertical-align: middle;"></td>
                    </tr>
                </table>

                <table class="bordeada">
                    <tr class="bg-oscuro">
                        <td style="width: 8%;">U. C.</td>
                        <td style="width: 10%;">CANTIDAD</td>
                        <td style="width: 52%;">DESCRIPCION</td>
                        <td style="width: 15%;">VALOR</td>
                        <td style="width: 15%;">TOTAL</td>
                    </tr>
                    <tr><td style="height:12px;"></td><td></td><td></td><td></td><td></td></tr>
                    <tr><td style="height:12px;"></td><td></td><td></td><td></td><td></td></tr>
                    <tr><td style="height:12px;"></td><td></td><td></td><td></td><td></td></tr>
                    <tr>
                        <td colspan="3" rowspan="3" style="vertical-align: bottom; padding: 4px;">
                            <span class="lbl">NOMBRE DEL TECNICO:</span> _____________________________________
                        </td>
                        <td class="val" style="text-align: right; font-size: 8.5px;">SUB TOTAL</td>
                        <td class="val">$</td>
                    </tr>
                    <tr>
                        <td class="val" style="text-align: right; font-size: 8.5px;">ABONO</td>
                        <td class="val">$</td>
                    </tr>
                    <tr>
                        <td class="val" style="text-align: right; font-size: 8.5px;">TOTAL</td>
                        <td class="val">$</td>
                    </tr>
                </table>

                <div class="terminos-modal">
                    1. EL ARTEFACTO INDIVIDUALIZADO, A PETICION DEL "CLIENTE" QUEDA A DISPOSICION DE LA EMPRESA PARA QUE ESTE EFECTUE LAS REVISIONES, CONFECCION DE REPUESTOS Y/O REPARACIONES QUE TECNICA Y ESTETICAMENTE REQUIERA PARA SA NORMAL Y CORRECTO FUNCIONAMIENTO.<br>
                    2. LA EMPRESA NO ASUME RESPONSABILIDAD POR EL DETERIORO NATURAL QUE SUFRAN LOS ARTEFACTOS REZAGADOS EN SUS BODEGAS Y/O TALLERES CUANDO ESTA PERMANENCIA SEA DE RESPONSABILIDAD DE "EL CLIENTE".<br>
                    3. "EL CLIENTE", DEBE RETIRAR SU ARTEFACTO EN UN PLAZO MAXIMO DE 15 DIAS CONTADOS DESDE LA FECHA DE SUSCRIPCION DE ESTE CONTRATO.
                </div>

                <div class="firmas-modal">
                    <div>CLIENTE</div>
                    <div>P.P. CONCESIONARIO</div>
                    <div>RECIBI CONFORME DEL CLIENTE</div>
                    <div>CED. I. Nº</div>
                </div>
            </div>
        `;

        document.getElementById('btn_confirmar_guardar').style.display = 'inline-block';
        document.getElementById('btn_imprimir_modal').style.display = 'none';
        if(document.getElementById('btn_pdf_modal')) document.getElementById('btn_pdf_modal').style.display = 'none';
        
        document.getElementById('modal_resumen').style.display = 'flex';

        document.getElementById('btn_confirmar_guardar').onclick = function() {
            let ordenesGuardadas = JSON.parse(localStorage.getItem('base_datos_ordenes') || '[]');
            const idx = ordenesGuardadas.findIndex(o => o.numero_orden === numOrdenActual);
            
            if (idx !== -1) {
                ordenesGuardadas[idx] = datos;
            } else {
                ordenesGuardadas.push(datos);
                localStorage.setItem('ultimo_numero_orden', numOrdenActual.toString());
            }

            localStorage.setItem('base_datos_ordenes', JSON.stringify(ordenesGuardadas));
            
            this.style.display = 'none'; 
            document.getElementById('btn_imprimir_modal').style.display = 'inline-block'; 
            if(document.getElementById('btn_pdf_modal')) document.getElementById('btn_pdf_modal').style.display = 'inline-block'; // Botón PDF visible
            
            mostrarBotonesImpresion(); 
            alert(`✅ Orden Nº ${String(numOrdenActual).padStart(5, '0')} guardada correctamente.`);
        };
    });

    // Controles del Modal
    document.getElementById('btn_cerrar_modal')?.addEventListener('click', () => {
        document.getElementById('modal_resumen').style.display = 'none';
    });

    document.getElementById('btn_imprimir_modal')?.addEventListener('click', () => {
        window.print();
    });

    // Imprimir Hoja (botón panel principal)
    document.getElementById('btn_imprimir')?.addEventListener('click', () => {
        window.print();
    });

    // Generar PDF (Hoja Completa principal)
    document.getElementById('btn_pdf')?.addEventListener('click', () => {
        const elemento = document.getElementById('boleta_pdf'); 
        if (!elemento) return;

        elemento.classList.add('modo-impresion'); 
        
        const rut = document.getElementById('c_rut')?.value || 'SinRUT';
        const nOrden = document.getElementById('numero_orden_display')?.textContent || '00000';

        const opt = {
            margin:       0.3,
            filename:     `Orden_${nOrden}_${rut}.pdf`,
            image:        { type: 'jpeg', quality: 0.98 },
            html2canvas:  { scale: 2 },
            jsPDF:        { unit: 'in', format: 'letter', orientation: 'portrait' }
        };
        
        html2pdf().set(opt).from(elemento).save().then(() => {
            elemento.classList.remove('modo-impresion');
        });
    });

    // Generar PDF desde la ventana Modal (NUEVO BOTÓN)
    document.getElementById('btn_pdf_modal')?.addEventListener('click', () => {
        const elemento = document.querySelector('.boleta-preview'); 
        if (!elemento) return;

        const rut = document.getElementById('c_rut')?.value || 'SinRUT';
        const nOrden = document.getElementById('numero_orden_display')?.textContent || '00000';

        const opt = {
            margin:       0.3,
            filename:     `Orden_Resumen_${nOrden}_${rut}.pdf`,
            image:        { type: 'jpeg', quality: 0.98 },
            html2canvas:  { scale: 2, useCORS: true }, 
            jsPDF:        { unit: 'in', format: 'letter', orientation: 'portrait' }
        };
        
        html2pdf().set(opt).from(elemento).save();
    });

    // --- 4. EJECUTAR INICIO ---
    inicializarFormulario();
});