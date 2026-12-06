"""
Tests del módulo de usuarios: solo el Administrador crea, edita, restablece
la contraseña y desactiva cuentas. Las cuentas no se borran.
"""

from rest_framework import status
from rest_framework.test import APIClient

from .models import Bitacora, CustomUser
from .serializers import USUARIO_PEDIDOS_WEB
from .tests import BaseAPITest

URL = "/api/usuarios/"
CLAVE = "Tenedor.2026"


class UsuariosTests(BaseAPITest):
    def _crear(self, **datos):
        body = {
            "username": "camila",
            "first_name": "Camila",
            "last_name": "Rojas",
            "rol": "cajero",
            "password": CLAVE,
        }
        body.update(datos)
        return self.client.post(URL, body, format="json")

    # --- Permisos ---------------------------------------------------------------

    def test_cajero_no_puede_ver_ni_crear_usuarios(self):
        self.auth(self.cajero)
        self.assertEqual(self.client.get(URL).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self._crear().status_code, status.HTTP_403_FORBIDDEN)
        r = self.client.post(f"{URL}{self.admin.pk}/desactivar/")
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_copropietario_no_administra_usuarios(self):
        socio = CustomUser.objects.create_user(
            username="socio", password=CLAVE, rol=CustomUser.Rol.COPROPIETARIO,
        )
        self.auth(socio)
        self.assertEqual(self.client.get(URL).status_code, status.HTTP_403_FORBIDDEN)

    def test_anonimo_no_entra(self):
        self.assertEqual(self.client.get(URL).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_no_se_puede_borrar(self):
        self.auth(self.admin)
        r = self.client.delete(f"{URL}{self.cajero.pk}/")
        self.assertEqual(r.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertTrue(CustomUser.objects.filter(pk=self.cajero.pk).exists())

    # --- Crear ------------------------------------------------------------------

    def test_admin_crea_cajero_que_puede_iniciar_sesion(self):
        self.auth(self.admin)
        r = self._crear()
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertNotIn("password", r.data)
        self.assertEqual(r.data["rol"], "cajero")
        self.assertTrue(r.data["is_active"])
        nuevo = CustomUser.objects.get(username="camila")
        self.assertTrue(nuevo.check_password(CLAVE))
        self.assertTrue(Bitacora.objects.filter(accion="usuario_creado", usuario=self.admin).exists())

        login = APIClient().post("/api/token/", {"username": "camila", "password": CLAVE}, format="json")
        self.assertEqual(login.status_code, status.HTTP_200_OK)

    def test_solo_se_asignan_admin_o_cajero(self):
        self.auth(self.admin)
        for rol in ("copropietario", "cocina", "trabajador"):
            r = self._crear(username=f"u-{rol}", rol=rol)
            self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST, rol)
        self.assertEqual(self._crear(username="jefa", rol="administrador").status_code, status.HTTP_201_CREATED)

    def test_usuario_repetido_o_reservado(self):
        self.auth(self.admin)
        self.assertEqual(self._crear(username="CAJERO_TEST").status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self._crear(username=USUARIO_PEDIDOS_WEB).status_code, status.HTTP_400_BAD_REQUEST)

    def test_contrasena_obligatoria_y_segura(self):
        self.auth(self.admin)
        sin_clave = self._crear(password="")
        self.assertEqual(sin_clave.status_code, status.HTTP_400_BAD_REQUEST)
        solo_numeros = self._crear(password="12345678")
        self.assertEqual(solo_numeros.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", solo_numeros.data)

    def test_lista_oculta_la_cuenta_interna_de_pedidos_web(self):
        CustomUser.objects.create_user(username=USUARIO_PEDIDOS_WEB, rol=CustomUser.Rol.CAJERO)
        self.auth(self.admin)
        nombres = [u["username"] for u in self.client.get(URL).data]
        self.assertIn("cajero_test", nombres)
        self.assertNotIn(USUARIO_PEDIDOS_WEB, nombres)

    # --- Editar y contraseña ----------------------------------------------------

    def test_admin_cambia_rol_y_nombre(self):
        self.auth(self.admin)
        r = self.client.patch(
            f"{URL}{self.cajero.pk}/", {"rol": "administrador", "first_name": "Ana"}, format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.cajero.refresh_from_db()
        self.assertEqual(self.cajero.rol, CustomUser.Rol.ADMINISTRADOR)
        self.assertEqual(self.cajero.first_name, "Ana")

    def test_no_cambia_su_propio_rol(self):
        self.auth(self.admin)
        r = self.client.patch(f"{URL}{self.admin.pk}/", {"rol": "cajero"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.rol, CustomUser.Rol.ADMINISTRADOR)

    def test_editar_no_cambia_la_contrasena(self):
        self.auth(self.admin)
        r = self.client.patch(f"{URL}{self.cajero.pk}/", {"password": CLAVE}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_restablecer_contrasena(self):
        self.auth(self.admin)
        r = self.client.post(f"{URL}{self.cajero.pk}/cambiar-clave/", {"password": CLAVE}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.cajero.refresh_from_db()
        self.assertTrue(self.cajero.check_password(CLAVE))
        corta = self.client.post(f"{URL}{self.cajero.pk}/cambiar-clave/", {"password": "abc"}, format="json")
        self.assertEqual(corta.status_code, status.HTTP_400_BAD_REQUEST)

    # --- Desactivar -------------------------------------------------------------

    def test_desactivar_impide_entrar_y_activar_lo_devuelve(self):
        self.auth(self.admin)
        r = self.client.post(f"{URL}{self.cajero.pk}/desactivar/")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertFalse(r.data["is_active"])

        login = APIClient().post("/api/token/", {"username": "cajero_test", "password": "pass1234"}, format="json")
        self.assertNotEqual(login.status_code, status.HTTP_200_OK)

        r = self.client.post(f"{URL}{self.cajero.pk}/activar/")
        self.assertTrue(r.data["is_active"])
        login = APIClient().post("/api/token/", {"username": "cajero_test", "password": "pass1234"}, format="json")
        self.assertEqual(login.status_code, status.HTTP_200_OK)

    def test_no_se_desactiva_a_si_misma(self):
        self.auth(self.admin)
        r = self.client.post(f"{URL}{self.admin.pk}/desactivar/")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_siempre_queda_un_administrador_activo(self):
        otra = CustomUser.objects.create_user(
            username="otra_admin", password=CLAVE, rol=CustomUser.Rol.ADMINISTRADOR,
        )
        self.auth(otra)
        # Con dos administradoras se puede desactivar a una.
        self.assertEqual(self.client.post(f"{URL}{self.admin.pk}/desactivar/").status_code, status.HTTP_200_OK)
        # Ya no queda otra administradora activa: no se puede pasar a otra a cajero ni desactivarla.
        self.auth(self.admin)  # force_authenticate no revisa is_active
        r = self.client.patch(f"{URL}{otra.pk}/", {"rol": "cajero"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        r = self.client.post(f"{URL}{otra.pk}/desactivar/")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        otra.refresh_from_db()
        self.assertTrue(otra.is_active)
        self.assertEqual(otra.rol, CustomUser.Rol.ADMINISTRADOR)
