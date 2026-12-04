"""Comprobación de clave más liviana para servidores con CPU limitada.

Django 6 usa 1 500 000 iteraciones. En instancias gratuitas cada ingreso
tardaba varios segundos. 100 000 deja el ingreso en menos de un segundo.
"""

from django.contrib.auth.hashers import PBKDF2PasswordHasher


class Pbkdf2PosHasher(PBKDF2PasswordHasher):
    iterations = 100_000
