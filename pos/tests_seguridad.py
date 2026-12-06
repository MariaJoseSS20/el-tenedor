"""
Tests de endurecimiento de seguridad — El Tenedor.
Cubren registro protegido en producción, matriz de roles, anti-CSRF en cookies JWT
y pedidos web públicos con cookie vencida.
"""

from decimal import Decimal
from unittest.mock import patch

from django.test import override_settings
from rest_framework import status
from rest_framework.test import APIClient

from .models import CustomUser, Producto
from .tests import BaseAPITest


class SeguridadRegistroTests(BaseAPITest):
    @override_settings(ALLOW_PUBLIC_REGISTRATION=False)
    def test_registro_publico_bloqueado_en_produccion(self):
        client = APIClient()
        r = client.post(
            "/api/registro/",
            {
                "username": "intruso",
                "password": "ClaveSegura123!",
                "password_confirm": "ClaveSegura123!",
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(CustomUser.objects.filter(username="intruso").exists())

    @override_settings(ALLOW_PUBLIC_REGISTRATION=False)
    def test_cajero_no_puede_registrar_usuarios_en_produccion(self):
        self.auth(self.cajero)
        r = self.client.post(
            "/api/registro/",
            {
                "username": "otro_cajero",
                "password": "ClaveSegura123!",
                "password_confirm": "ClaveSegura123!",
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    @override_settings(ALLOW_PUBLIC_REGISTRATION=False)
    def test_admin_puede_registrar_cajero_en_produccion(self):
        self.auth(self.admin)
        r = self.client.post(
            "/api/registro/",
            {
                "username": "cajero_nuevo_prod",
                "password": "ClaveSegura123!",
                "password_confirm": "ClaveSegura123!",
            },
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        nuevo = CustomUser.objects.get(username="cajero_nuevo_prod")
        self.assertEqual(nuevo.rol, CustomUser.Rol.CAJERO)


class MatrizRolesCajaTests(BaseAPITest):
    def setUp(self):
        super().setUp()
        self.cocina = CustomUser.objects.create_user(
            username="cocina_sec",
            password="pass1234",
            rol=CustomUser.Rol.COCINA,
        )
        self.trabajador = CustomUser.objects.create_user(
            username="trabajador_sec",
            password="pass1234",
            rol=CustomUser.Rol.TRABAJADOR,
        )
        self.copropietario = CustomUser.objects.create_user(
            username="copropietario_sec",
            password="pass1234",
            rol=CustomUser.Rol.COPROPIETARIO,
        )

    def test_roles_sin_caja_no_acceden_a_egresos_gastos_turnos_ni_pedidos(self):
        for usuario in (self.cocina, self.trabajador, self.copropietario):
            self.auth(usuario)
            with self.subTest(rol=usuario.rol):
                self.assertEqual(
                    self.client.get("/api/egresos/").status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                self.assertEqual(
                    self.client.get("/api/egresos/efectivo-disponible/").status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                self.assertEqual(
                    self.client.post(
                        "/api/egresos/",
                        {"monto": "1000", "descripcion": "Compra"},
                        format="json",
                    ).status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                self.assertEqual(
                    self.client.get("/api/gastos/").status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                self.assertEqual(
                    self.client.post(
                        "/api/gastos/",
                        {
                            "tipo": "gasto",
                            "categoria": "insumos",
                            "descripcion": "Hielo",
                            "monto": "2000",
                            "medio_pago": "efectivo",
                        },
                        format="json",
                    ).status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                self.assertEqual(
                    self.client.get("/api/turnos/").status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                self.assertEqual(
                    self.client.get("/api/turnos/actual/").status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                self.assertEqual(
                    self.client.get("/api/pedidos/").status_code,
                    status.HTTP_403_FORBIDDEN,
                )


class CookieCsrfYPedidoPublicoTests(BaseAPITest):
    @override_settings(
        DEBUG=False,
        CORS_ALLOWED_ORIGINS=["https://pos.eltenedor.cl"],
        CSRF_TRUSTED_ORIGINS=["https://pos.eltenedor.cl"],
    )
    def test_cookie_jwt_bloquea_origen_externo_en_post_y_permite_origen_confiable(self):
        client = APIClient()
        login = client.post(
            "/api/token/",
            {"username": self.cajero.username, "password": "pass1234"},
            format="json",
        )
        self.assertEqual(login.status_code, status.HTTP_200_OK)

        payload_venta = {
            "metodo_pago": "efectivo",
            "tipo_entrega": "retiro",
            "cobro_delivery": "0",
            "detalles": [{"producto": self.producto.id, "cantidad": 1}],
        }

        # Origen malicioso: bloqueado (403)
        bloqueado = client.post(
            "/api/ventas/",
            payload_venta,
            format="json",
            HTTP_ORIGIN="https://sitio-malicioso.example",
        )
        self.assertEqual(bloqueado.status_code, status.HTTP_403_FORBIDDEN)

        # Origen confiable: permitido (201)
        permitido = client.post(
            "/api/ventas/",
            payload_venta,
            format="json",
            HTTP_ORIGIN="https://pos.eltenedor.cl",
        )
        self.assertEqual(permitido.status_code, status.HTTP_201_CREATED)

    def test_pedido_web_publico_funciona_con_cookie_jwt_expirada(self):
        prod = Producto.objects.create(
            nombre="Handroll Test",
            precio=Decimal("4500.00"),
            categoria=Producto.Categoria.CEVICHES,
        )
        client = APIClient()
        client.cookies["el_tenedor_access"] = "token.expirado.invalido"

        with patch("pos.views.pedidos_web_abiertos", return_value=True):
            r = client.post(
                "/api/pedidos/",
                {
                    "nombre_cliente": "María Pérez",
                    "telefono": "+56912345678",
                    "tipo_entrega": "retiro",
                    "metodo_pago": "tienda",
                    "detalles": [{"producto": prod.id, "cantidad": 1}],
                },
                format="json",
            )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertIn("pedido_id", r.data)

    def test_logout_revoca_refresh_token_y_refresh_bloquea_origen_externo(self):
        client = APIClient()
        login_res = client.post(
            "/api/token/",
            {"username": self.cajero.username, "password": "pass1234"},
            format="json",
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        refresh_token = login_res.data["refresh"]

        # Refresh vía cookie desde origen no autorizado es bloqueado
        bloqueado = client.post(
            "/api/token/refresh/",
            {},
            format="json",
            HTTP_ORIGIN="https://atacante.example",
        )
        self.assertEqual(bloqueado.status_code, status.HTTP_403_FORBIDDEN)

        # Logout revoca el refresh token
        out = client.post(
            "/api/logout/",
            {},
            format="json",
            HTTP_ORIGIN="http://localhost:5180",
        )
        self.assertEqual(out.status_code, status.HTTP_200_OK)

        # Intentar reutilizar el refresh token revocado devuelve 401
        reuso = client.post(
            "/api/token/refresh/",
            {"refresh": refresh_token},
            format="json",
        )
        self.assertEqual(reuso.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_direccion_ip_respeta_num_proxies(self):
        from django.test import RequestFactory
        from pos.views.comun import direccion_ip

        rf = RequestFactory()
        req = rf.get(
            "/api/bitacora/",
            REMOTE_ADDR="10.0.0.1",
            HTTP_X_FORWARDED_FOR="1.2.3.4, 203.0.113.50",
        )
        with override_settings(REST_FRAMEWORK={"NUM_PROXIES": 1}):
            self.assertEqual(direccion_ip(req), "203.0.113.50")
        with override_settings(REST_FRAMEWORK={"NUM_PROXIES": 0}):
            self.assertEqual(direccion_ip(req), "10.0.0.1")

    def test_carta_publica_excluye_productos_eliminados(self):
        Producto.objects.create(
            nombre="Producto Eliminado",
            precio=Decimal("3000.00"),
            categoria=Producto.Categoria.PICOTEO,
            estado=Producto.Estado.ACTIVO,
            eliminado=True,
        )
        r = APIClient().get("/api/carta/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        nombres = [p["nombre"] for p in r.data]
        self.assertNotIn("Producto Eliminado", nombres)

