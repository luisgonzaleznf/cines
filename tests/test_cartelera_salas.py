import io
import unittest
from email.message import Message
from unittest.mock import patch
from urllib.response import addinfourl

from cines import cartelera, salas

ROOM = """<div><h5>Sala 1<span>Renoir Retiro</span> </h5><div><div>
<table><tbody>
<tr><td><i></i></td><td>Sonido</td><td>Estéreo</td></tr>
<tr><td></td><td>Personas con movilidad reducida</td><td><p>Accesible&nbsp;por<br>ascensor</p></td></tr>
<tr><td></td><td>Aforo</td><td>86</td></tr>
<tr><td><i class="fa fa-laptop"></td><td>HDMI</td><td>Sí</td></tr>
</tbody></table></div></div></div>"""
CINEMA = {"id": 16988769, "localidad_nombre": " MADRID ", "nombre": "https://example.invalid/"}
URL = "https://www.cinesrenoir.com/cine/renoir-retiro/salas/"


class RoomsTest(unittest.TestCase):
    def test_room_format(self):
        second = ROOM.replace("Sala 1", "Sala 2").replace(
            "<p>Accesible&nbsp;por<br>ascensor</p>", "No accesible"
        )
        rooms = salas._parse_rooms(ROOM + second, "Renoir Retiro")
        self.assertEqual(
            rooms,
            [
                {
                    "numero": 1,
                    "aforo": 86,
                    "movilidad_reducida": "Accesible por ascensor",
                    "sonido": "Estéreo",
                },
                {"numero": 2, "aforo": 86, "movilidad_reducida": "No accesible", "sonido": "Estéreo"},
            ],
        )
        for bad in (
            "",
            "<html/>",
            ROOM + ROOM,
            ROOM + "<div>",
            second.replace("Retiro", "Otro"),
            second.replace("86", "0"),
            second.replace("Sonido", "Aforo"),
            second.replace("No accesible", ""),
            second.replace("No", "<b>No</b>"),
        ):
            self.assertEqual(salas._parse_rooms(bad, "Renoir Retiro"), [], bad)

    @patch("cines.salas.open_request", side_effect=AssertionError)
    def test_unknown_venue_or_demo(self, request):
        self.assertEqual(cartelera.rooms(dict(CINEMA, localidad_nombre="Barcelona")), ([], ""))
        self.assertEqual(cartelera.rooms(dict(CINEMA, id=1, nombre="Renoir Retiro")), ([], ""))
        self.assertEqual(cartelera.rooms(CINEMA, demo=True), ([], ""))

    @patch("urllib.request.HTTPSHandler.https_open")
    def test_redirect_is_never_followed(self, send):
        headers = Message()
        headers["Location"] = "https://example.invalid/"
        redirect = addinfourl(io.BytesIO(), headers, URL, 302)
        redirect.msg = "Found"
        send.side_effect = [redirect, AssertionError("redirección fuera del origen oficial")]
        self.assertEqual(cartelera.rooms(CINEMA), ([], URL))
        send.assert_called_once()

    @patch("cines.salas.open_request")
    def test_room_request(self, request):
        for status, mime, body, count in (
            (200, "text/html; charset=utf-8", ROOM, 1),
            (302, "text/html", ROOM, 0),
            (500, "text/html", ROOM, 0),
            (200, "text/plain", ROOM, 0),
            (200, "text/html", ROOM + " " * (128 << 10), 0),
            (200, "text/html", "<div></div>", 0),
        ):
            stream = io.BytesIO(body.encode())
            stream.status = status
            stream.headers = Message()
            stream.headers["Content-Type"] = mime
            request.return_value = stream
            rooms, url = cartelera.rooms(CINEMA)
            self.assertEqual((len(rooms), url), (count, URL))
            self.assertEqual(request.call_args.args[0].full_url, URL)
            self.assertEqual(request.call_args.kwargs["timeout"], 5)
        request.side_effect = OSError()
        self.assertEqual(cartelera.rooms(CINEMA), ([], URL))
