"""Pruebas de las consultas en segundo plano, sin abrir una ventana Tkinter."""

import queue
import threading
import unittest

from client import monitor
from client.api_client import ErrorConexion, SinMediciones, UltimaMedicion

MEDICION = UltimaMedicion(
    temperatura=26.5,
    humedad=65.2,
    medida_en="2026-11-27T18:00:00Z",
)


class ClienteFalso:
    """Devuelve respuestas preparadas o lanza la excepcion indicada."""

    def __init__(self, respuestas):
        self.respuestas = list(respuestas)
        self.llamadas = 0

    def consultar(self):
        indice = min(self.llamadas, len(self.respuestas) - 1)
        respuesta = self.respuestas[indice]
        self.llamadas += 1
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta


class ClienteBloqueante:
    """Simula una peticion HTTP que tarda hasta que la prueba la libera."""

    def __init__(self):
        self.iniciado = threading.Event()
        self.liberar = threading.Event()
        self.llamadas = 0

    def consultar(self):
        self.llamadas += 1
        self.iniciado.set()
        self.liberar.wait(2)
        return MEDICION


class ConsultarUnaVezTest(unittest.TestCase):
    def test_mapea_medicion_sin_datos_y_error_de_conexion(self):
        casos = (
            (MEDICION, monitor.EstadoConsulta.OK),
            (SinMediciones("sin datos"), monitor.EstadoConsulta.SIN_DATOS),
            (ErrorConexion("sin red"), monitor.EstadoConsulta.ERROR),
        )

        for respuesta, estado in casos:
            with self.subTest(estado=estado):
                resultado = monitor.consultar_una_vez(ClienteFalso([respuesta]))
                self.assertIs(resultado.estado, estado)

    def test_conserva_la_medicion_y_el_mensaje_de_error(self):
        exitoso = monitor.consultar_una_vez(ClienteFalso([MEDICION]))
        self.assertEqual(exitoso.medicion, MEDICION)

        fallido = monitor.consultar_una_vez(ClienteFalso([ErrorConexion("sin red")]))
        self.assertIsNone(fallido.medicion)
        self.assertIn("sin red", fallido.mensaje)


class MonitorUltimaMedicionTest(unittest.TestCase):
    def test_actualizacion_manual_no_bloquea_y_evita_solapamiento(self):
        cliente = ClienteBloqueante()
        resultados: queue.Queue = queue.Queue()
        nombres_hilo: queue.Queue = queue.Queue()

        def al_resultado(resultado):
            nombres_hilo.put(threading.current_thread().name)
            resultados.put(resultado)

        monitor_obj = monitor.MonitorUltimaMedicion(
            cliente,
            intervalo_segundos=60,
            al_resultado=al_resultado,
        )

        try:
            self.assertTrue(monitor_obj.solicitar_actualizacion())
            self.assertTrue(cliente.iniciado.wait(1))
            self.assertTrue(resultados.empty())
            self.assertFalse(monitor_obj.solicitar_actualizacion())
        finally:
            cliente.liberar.set()

        resultado = resultados.get(timeout=2)
        self.assertIs(resultado.estado, monitor.EstadoConsulta.OK)
        self.assertEqual(cliente.llamadas, 1)
        self.assertEqual(nombres_hilo.get_nowait(), "consulta-ultima-medicion")

    def test_consulta_periodica_notifica_varias_veces(self):
        cliente = ClienteFalso([MEDICION])
        resultados: queue.Queue = queue.Queue()
        monitor_obj = monitor.MonitorUltimaMedicion(
            cliente,
            intervalo_segundos=0.01,
            al_resultado=resultados.put,
        )

        monitor_obj.iniciar()
        try:
            primero = resultados.get(timeout=2)
            segundo = resultados.get(timeout=2)
        finally:
            monitor_obj.detener()
            monitor_obj.esperar(2)

        self.assertIs(primero.estado, monitor.EstadoConsulta.OK)
        self.assertIs(segundo.estado, monitor.EstadoConsulta.OK)
        self.assertGreaterEqual(cliente.llamadas, 2)

    def test_iniciar_dos_veces_no_duplica_el_hilo_periodico(self):
        cliente = ClienteFalso([MEDICION])
        resultados: queue.Queue = queue.Queue()
        monitor_obj = monitor.MonitorUltimaMedicion(
            cliente,
            intervalo_segundos=60,
            al_resultado=resultados.put,
        )

        monitor_obj.iniciar()
        monitor_obj.iniciar()
        try:
            resultados.get(timeout=2)
        finally:
            monitor_obj.detener()
            monitor_obj.esperar(2)

        self.assertEqual(cliente.llamadas, 1)

    def test_rechaza_intervalo_no_positivo(self):
        for intervalo in (0, -1):
            with self.subTest(intervalo=intervalo):
                with self.assertRaises(ValueError):
                    monitor.MonitorUltimaMedicion(
                        ClienteFalso([MEDICION]),
                        intervalo_segundos=intervalo,
                    )


if __name__ == "__main__":
    unittest.main()
