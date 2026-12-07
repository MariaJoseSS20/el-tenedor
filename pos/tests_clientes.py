"""
Tests de las cuentas de clientes de la página de pedidos web.

Los clientes no son usuarios del POS: su sesión no abre ninguna ruta del
personal, y la sesión del personal no abre las rutas de clientes.
"""

from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from .clientes import SESION_COOKIE, _hash_token, normalizar_rut
from .models import Cliente, Pedido, RecuperacionClaveCliente
from .tests import BaseAPITest

CLAVE = "Sushi.Punta2026"
ORIGEN = {"HTTP_ORIGIN": "http://testserver"}


class ClientesTests(BaseAPITest):
    def setUp(self):
        super().setUp()
        self.web = APIClient()
        for parche in (
            patch("pos.views.PedidoViewSet.get_throttles", return_value=[]),
            patch("pos.views.pedidos_web_abiertos", return_value=True),
            patch("pos.clientes.ClientesThrottle.allow_request", return_value=True),
        ):
            parche.start()
            self.addCleanup(parche.stop)

    def _registrar(self, client=None, **datos):
        body = {
            "email": "camila@example.com",
            "password": CLAVE,
            "nombre": "Camila",
            "apellidos": "Rojas Soto",
            "telefono": "+56 9 1234 5678",
            "direccion": "Av. Bulnes 123",
            "rut": "",
            "acepta_privacidad": True,
        }
        body.update(datos)
        return (client or self.web).post("/api/clientes/registro/", body, format="json")

    def _pedir(self, client):
        return client.post(
            "/api/pedidos/",
            {
                "nombre_cliente": "Camila Rojas",
                "telefono": "+56912345678",
                "tipo_entrega": "retiro",
                "metodo_pago": "tienda",
                "detalles": [{"producto": self.producto.id, "cantidad": 1}],
            },
            format="json",
        )

    # --- RUT ---------------------------------------------------------------------

    def test_normalizar_rut(self):
        self.assertEqual(normalizar_rut("12.345.678-5"), "12345678-5")
        self.assertEqual(normalizar_rut(""), "")
        with self.assertRaises(ValueError):
            normalizar_rut("12.345.678-9")

    # --- Registro e ingreso ------------------------------------------------------

    def test_registro_crea_cuenta_con_consentimiento_y_sesion(self):
        r = self._registrar()
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertNotIn("password", r.data)
        self.assertIn(SESION_COOKIE, r.cookies)
        cliente = Cliente.objects.get(email="camila@example.com")
        self.assertNotEqual(cliente.password, CLAVE)
        self.assertTrue(cliente.check_password(CLAVE))
        self.assertIsNotNone(cliente.acepta_privacidad_en)
        self.assertEqual(cliente.rut, "")
        yo = self.web.get("/api/clientes/yo/")
        self.assertEqual(yo.status_code, status.HTTP_200_OK)
        self.assertEqual(yo.data["nombre"], "Camila")

    def test_registro_sin_consentimiento_se_rechaza(self):
        r = self._registrar(acepta_privacidad=False)
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("acepta_privacidad", r.data)
        self.assertFalse(Cliente.objects.exists())

    def test_correo_repetido_se_rechaza(self):
        self._registrar()
        r = self._registrar(client=APIClient(), email="CAMILA@example.com")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Cliente.objects.count(), 1)

    def test_rut_opcional_valido_o_rechazado(self):
        r = self._registrar(rut="12.345.678-9")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("rut", r.data)
        r = self._registrar(rut="12.345.678-5")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(Cliente.objects.get().rut, "12345678-5")

    def test_contrasena_debil_se_rechaza(self):
        r = self._registrar(password="12345678")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_ingresar_y_salir(self):
        self._registrar()
        otro = APIClient()
        mala = otro.post("/api/clientes/ingresar/", {"email": "camila@example.com", "password": "otra-clave-1"}, format="json")
        self.assertEqual(mala.status_code, status.HTTP_400_BAD_REQUEST)
        ok = otro.post("/api/clientes/ingresar/", {"email": "Camila@Example.com", "password": CLAVE}, format="json")
        self.assertEqual(ok.status_code, status.HTTP_200_OK, ok.data)
        self.assertEqual(otro.get("/api/clientes/yo/").status_code, status.HTTP_200_OK)
        otro.post("/api/clientes/salir/", **ORIGEN)
        self.assertEqual(otro.get("/api/clientes/yo/").status_code, status.HTTP_401_UNAUTHORIZED)

    # --- Separación del POS ------------------------------------------------------

    def test_sesion_de_cliente_no_abre_el_pos(self):
        self._registrar()
        for ruta in ("/api/ventas/", "/api/pedidos/", "/api/me/", "/api/usuarios/"):
            r = self.web.get(ruta)
            self.assertIn(
                r.status_code,
                (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND),
                ruta,
            )

    def test_personal_no_entra_a_rutas_de_clientes(self):
        self.auth(self.admin)
        self.assertEqual(self.client.get("/api/clientes/yo/").status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(self.client.get("/api/clientes/pedidos/").status_code, status.HTTP_401_UNAUTHORIZED)

    def test_cookie_alterada_no_sirve(self):
        self._registrar()
        self.web.cookies[SESION_COOKIE] = self.web.cookies[SESION_COOKIE].value + "x"
        self.assertEqual(self.web.get("/api/clientes/yo/").status_code, status.HTTP_401_UNAUTHORIZED)

    def test_sesion_por_cabecera_si_el_navegador_bloquea_cookies(self):
        r = self._registrar()
        sesion = r.data["sesion"]
        sin_cookies = APIClient(HTTP_X_CLIENTE_SESION=sesion)
        self.assertEqual(sin_cookies.get("/api/clientes/yo/").status_code, status.HTTP_200_OK)
        # Con la cabecera no hace falta Origin: otro sitio no puede enviarla.
        r = sin_cookies.patch("/api/clientes/yo/", {"telefono": "+56 9 5555 4444"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        pedido = self._pedir(sin_cookies)
        self.assertEqual(Pedido.objects.get(pk=pedido.data["pedido_id"]).cliente.email, "camila@example.com")

    def test_escritura_con_cookie_exige_origen_conocido(self):
        self._registrar()
        r = self.web.patch(
            "/api/clientes/yo/", {"telefono": "+56 9 5555 4444"}, format="json",
            HTTP_ORIGIN="https://sitio-malo.example",
        )
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    # --- Pedidos -----------------------------------------------------------------

    def test_pedido_con_sesion_queda_en_mis_pedidos(self):
        self._registrar()
        r = self._pedir(self.web)
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        pedido = Pedido.objects.get(pk=r.data["pedido_id"])
        self.assertEqual(pedido.cliente.email, "camila@example.com")

        lista = self.web.get("/api/clientes/pedidos/")
        self.assertEqual(lista.status_code, status.HTTP_200_OK)
        self.assertEqual(len(lista.data), 1)
        self.assertEqual(lista.data[0]["id"], pedido.pk)
        self.assertEqual(lista.data[0]["estado"], "por_aceptar")
        self.assertEqual(lista.data[0]["detalles"][0]["producto"], "Roll Test")

    def test_pedido_sin_sesion_sigue_funcionando(self):
        r = self._pedir(APIClient())
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertIsNone(Pedido.objects.get(pk=r.data["pedido_id"]).cliente)

    def test_no_ve_pedidos_de_otro_cliente(self):
        self._registrar()
        self._pedir(self.web)
        otro = APIClient()
        self._registrar(client=otro, email="otro@example.com")
        self.assertEqual(otro.get("/api/clientes/pedidos/").data, [])

    # --- Perfil y borrado --------------------------------------------------------

    def test_actualizar_datos(self):
        self._registrar()
        r = self.web.patch(
            "/api/clientes/yo/",
            {"telefono": "+56 9 8765 4321", "rut": "12.345.678-5", "email": "cambio@example.com"},
            format="json",
            **ORIGEN,
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        cliente = Cliente.objects.get()
        self.assertEqual(cliente.telefono, "+56 9 8765 4321")
        self.assertEqual(cliente.rut, "12345678-5")
        self.assertEqual(cliente.email, "camila@example.com")  # el correo no se cambia aquí

    def test_borrar_cuenta_pide_contrasena_y_conserva_pedidos(self):
        self._registrar()
        pedido_id = self._pedir(self.web).data["pedido_id"]
        r = self.web.delete("/api/clientes/yo/", {"password": "incorrecta"}, format="json", **ORIGEN)
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        r = self.web.delete("/api/clientes/yo/", {"password": CLAVE}, format="json", **ORIGEN)
        self.assertEqual(r.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Cliente.objects.exists())
        self.assertIsNone(Pedido.objects.get(pk=pedido_id).cliente)

    # --- Recuperar contraseña ----------------------------------------------------

    def test_recuperar_envia_correo_y_restablece(self):
        self._registrar()
        r = APIClient().post("/api/clientes/recuperar/", {"email": "camila@example.com"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("?recuperar=", mail.outbox[0].body)
        token = mail.outbox[0].body.split("?recuperar=")[1].split()[0]

        nuevo = APIClient()
        nueva_clave = "Gohan.Nuevo2026"
        r = nuevo.post("/api/clientes/restablecer/", {"token": token, "password": nueva_clave}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertTrue(Cliente.objects.get().check_password(nueva_clave))
        # La sesión antigua se cierra; la nueva funciona.
        self.assertEqual(self.web.get("/api/clientes/yo/").status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(nuevo.get("/api/clientes/yo/").status_code, status.HTTP_200_OK)
        # El enlace es de un solo uso.
        r = APIClient().post("/api/clientes/restablecer/", {"token": token, "password": "Otra.Clave2026"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_recuperar_no_revela_si_el_correo_existe(self):
        r = APIClient().post("/api/clientes/recuperar/", {"email": "nadie@example.com"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 0)

    def test_enlace_vencido_no_sirve(self):
        self._registrar()
        RecuperacionClaveCliente.objects.create(
            cliente=Cliente.objects.get(),
            token_hash=_hash_token("token-viejo"),
            expira_en=timezone.now() - timedelta(minutes=1),
        )
        r = APIClient().post("/api/clientes/restablecer/", {"token": "token-viejo", "password": "Gohan.Nuevo2026"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
