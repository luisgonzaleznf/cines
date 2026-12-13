import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from cines import cartelera
from cines.errors import SchemaError, UpstreamError

DAY = "2026-12-13"
TICKET = "https://www.carteleracines.es/tickets/click/h/x_2/s/mcp/l/madrid-1/"
PLACE = {"ciudad": "Villa", "radio": 5}


def content(text):
    return {"content": [{"type": "text", "text": text}]}


def reply(data):
    return content(json.dumps({"ok": True, "data": data}))


def arguments(post):
    return json.loads(post.call_args.args[0])["params"]


def response(data):
    stream = io.BytesIO(data)
    stream.status = 200
    return stream


class CarteleraTest(unittest.TestCase):
    def setUp(self):
        self.client = cartelera.Client()

    @patch("cines.cartelera._post")
    def test_batch_and_dates(self, post):
        post.return_value = reply(
            {
                "peliculas": [
                    {"titulo": "Sin pases", "cines": []},
                    {
                        "id": 5,
                        "titulo": "Órbita\x1b",
                        "ano": "2025",
                        "duracion": 92,
                        "cines": {
                            "alameda": {
                                "id": 12,
                                "sesiones": [
                                    {
                                        "fecha": DAY,
                                        "hora": "23:30:00",
                                        "version": " VOSE ",
                                        "urlticket": TICKET,
                                    }
                                ],
                            }
                        },
                    },
                ]
            }
        )
        self.assertEqual(
            self.client.releases("Villa", DAY, "2026-12-20"),
            [
                {
                    "film_id": 5,
                    "cinema_id": 12,
                    "year": 2025,
                    "minutes": 92,
                    "title": "Órbita",
                    "original": "",
                    "date": DAY,
                    "hour": "23:30:00",
                    "version": "VOSE",
                    "url": TICKET,
                    "release": "",
                }
            ],
        )
        self.assertEqual(
            arguments(post),
            {
                "name": "get_cartelera_localidad",
                "arguments": {
                    "localidad": "Villa",
                    "fecha_inicio": DAY,
                    "fecha_fin": "2026-12-20",
                    "solo_estrenos": True,
                },
            },
        )
        self.client.listings("Villa", DAY)
        self.assertNotIn("solo_estrenos", arguments(post)["arguments"])

    @patch("cines.cartelera._post")
    def test_title(self, post):
        post.return_value = reply(
            {
                "pelicula": {"titulo": "Órbita", "titulo_original": "The Orbit", "duracion": "99"},
                "sesiones": [
                    {"id_cine": 12, "fecha": DAY, "hora": "00:01:00", "urlticket": TICKET + "?a=1"}
                ],
            }
        )
        for title in ("orbita", "THE ORBIT"):
            (row,) = self.client.listings("Villa", DAY, title)
            self.assertEqual((row["cinema_id"], row["minutes"], row["url"]), (12, 99, ""))
            self.assertEqual(arguments(post)["name"], "find_movie_showtimes")
        for title in ("Órbita 2", "Orbit", "..."):
            with self.assertRaisesRegex(RuntimeError, "no coincide"):
                self.client.listings("Villa", DAY, title)

    def test_ticket_origin_and_path(self):
        self.assertTrue(cartelera.valid_ticket(TICKET))
        for url in (
            TICKET.replace("https:", "http:"),
            TICKET.replace(".es/", ".es@otro.invalid/"),
            TICKET + "\n",
            TICKET + "#x",
            TICKET + "?url=x",
            TICKET + "../a",
            TICKET + "%2f",
            "https://www.carteleracines.es/tickets/click/",
            "data:text/plain,x",
            None,
        ):
            self.assertFalse(cartelera.valid_ticket(url), url)

    @patch("cines.cartelera._post")
    def test_schema_errors_are_never_empty_lists(self, post):
        for result in (
            content("invalid"),
            {"content": [{"type": "image"}]},
            reply({}),
            reply({"peliculas": None}),
            reply({"peliculas": [{"cines": [{"id": 7}]}]}),
            reply({"peliculas": [{"cines": None}]}),
            reply({"peliculas": [{"cines": {"x": {"id": 1, "sesiones": [{"id_cine": 2}]}}}]}),
            reply({"peliculas": [{"cines": {"x": {"id": True, "sesiones": [{}]}}}]}),
        ):
            post.return_value = result
            with self.subTest(result=result), self.assertRaises(SchemaError):
                self.client.listings("Villa", DAY)
        for data in ({}, {"pelicula": {"titulo": "X"}, "sesiones": [{}]}):
            post.return_value = reply(data)
            with self.assertRaises(SchemaError):
                self.client.listings("Villa", DAY, "X")
        post.return_value = reply({"peliculas": []})
        self.assertEqual(self.client.listings("Villa", DAY), [])

    @patch("cines.cartelera._post")
    def test_nearby_filters_and_public_arguments(self, post):
        cinema = {"id": 1, "nombre": "Alameda", "localidad_nombre": "Villa"}
        post.return_value = reply(
            [
                dict(cinema, distancia_km=5, codigo_postal=35001),
                dict(cinema, distancia_km=5.01),
                dict(cinema, distancia_km=-1),
                cinema,
                dict(cinema, distancia_km=1, nombre="\t "),
            ]
        )
        self.assertEqual(
            self.client.nearby(dict(PLACE, ocupado=["10:00-11:00"])),
            [
                dict(cinema, distancia_km=5, codigo_postal="35001", direccion=""),
            ],
        )
        self.assertEqual(
            arguments(post)["arguments"], {"localidad": "Villa", "radio_km": 5, "limit": 50}
        )
        self.client.nearby({"coords": "40.4,-3.7", "radio": 4})
        self.assertEqual(
            arguments(post)["arguments"], {"lat": 40.4, "lng": -3.7, "radio_km": 4, "limit": 50}
        )

    @patch("cines.cartelera._post")
    def test_movie_whitelist(self, post):
        post.return_value = reply(
            {
                "id": 12,
                "titulo": "Una noche",
                "titulo_original": "A Night",
                "duracion": "99",
                "fecha_estreno": "2026-05-01",
                "sinopsis": "<p>Texto &amp; texto</p>\x07",
                "actores_texto": "Alba",
                "directores_texto": "Carmen",
                "calificacion": 12,
                "slug": "otro",
            }
        )
        self.assertEqual(
            self.client.movie("A Night"),
            {
                "fuente": "CarteleraCines.es",
                "pelicula_id": 12,
                "titulo": "Una noche",
                "titulo_original": "A Night",
                "anio": 2026,
                "duracion_min": 99,
                "fecha_estreno": "2026-05-01",
                "sinopsis": "Texto & texto",
                "reparto": "Alba",
                "direccion": "Carmen",
                "calificacion": "12",
            },
        )
        with self.assertRaisesRegex(RuntimeError, "no coincide"):
            self.client.movie("Una noche más")
        post.return_value = reply(
            {"id": 12, "titulo": "Otra", "duracion": 1441, "fecha_estreno": "2026-02-31"}
        )
        movie = self.client.movie("Otra")
        self.assertNotIn("fecha_estreno", movie)
        self.assertNotIn("duracion_min", movie)

    @patch("cines.cartelera._post")
    def test_cache_scoped_by_client_arguments_and_time(self, post):
        post.return_value = reply([])
        with patch("cines.cartelera.time.monotonic", return_value=0) as clock:
            self.client.nearby(PLACE).append({"id": -1})
            clock.return_value = 29
            self.assertEqual(self.client.nearby(PLACE), [])
            self.assertEqual(post.call_count, 1)
            cartelera.Client().nearby(PLACE)
            self.client.nearby(dict(PLACE, ciudad="Vigo"))
            clock.return_value = 30
            self.client.nearby(PLACE)
            self.assertEqual(post.call_count, 4)

    @patch("cines.cartelera._post")
    def test_cache_size_and_query_privacy(self, post):
        post.return_value = content(
            json.dumps(
                {
                    "ok": True,
                    "query": {"lat": 40.123456, "lng": -3.456789},
                    "data": [],
                }
            )
        )
        for radius in range(1, 15):
            self.client.nearby({"coords": "40.123456,-3.456789", "radio": radius})
            self.assertLessEqual(len(self.client._cache), 12)
        self.assertNotIn("40.123456", repr(self.client._cache))
        self.assertNotIn("-3.456789", repr(self.client._cache))

    @patch("cines.cartelera._post")
    def test_failed_or_large_replies_are_not_cached(self, post):
        for result in ({"isError": True}, {"content": []}, content('{"ok":false}'), reply(None)):
            post.return_value = result
            with self.assertRaises(UpstreamError):
                self.client.nearby(PLACE)
        post.return_value = content(json.dumps({"ok": True, "data": [], "other": "x" * (2 << 20)}))
        self.client.nearby(PLACE)
        self.client.nearby(PLACE)
        self.assertEqual(post.call_count, 6)

    @patch("cines.cartelera.open_request")
    def test_json_rpc_and_event_stream(self, request):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "result": reply([])}).encode()
        for data in (body, b"event: message\r\ndata: " + body + b"\r\n\r\n"):
            request.return_value = response(data)
            self.assertEqual(cartelera.Client().nearby(PLACE), [])
            sent = request.call_args.args[0]
            self.assertEqual(sent.get_method(), "POST")
            self.assertEqual(sent.full_url, "https://www.carteleracines.es/mcp_server.php")
            self.assertEqual(json.loads(sent.data)["method"], "tools/call")
        request.side_effect = [OSError(), response(b'{"error":{"code":-1}}'), response(b"<html>")]
        for error in (UpstreamError, UpstreamError, SchemaError):
            with self.assertRaises(error):
                self.client.nearby(PLACE)

    @patch("cines.cartelera.open_request")
    def test_response_limit_and_slow_stream(self, request):
        request.return_value = response(b"x" * 60)
        with patch("cines.cartelera._MAX_RESPONSE", 32), self.assertRaisesRegex(SchemaError, "grande"):
            self.client.nearby(PLACE)
        request.return_value = response(b"x" * 1024)
        with (
            patch("cines.salas.monotonic", side_effect=[0, float("inf")]),
            self.assertRaises(UpstreamError),
        ):
            self.client.nearby(PLACE)

    @patch("cines.cartelera.open_request")
    def test_quota_timeout_and_recovery(self, request):
        request.side_effect = [
            self.enterContext(
                HTTPError(
                    "https://www.carteleracines.es/mcp_server.php", 429, "Too Many Requests", {}, None
                )
            ),
            TimeoutError(),
            response(json.dumps({"jsonrpc": "2.0", "id": 1, "result": reply([])}).encode()),
        ]
        for expected in ("HTTP 429", "tiempo"):
            with self.assertRaisesRegex(UpstreamError, expected):
                self.client.nearby(PLACE)
        self.assertEqual(self.client.nearby(PLACE), [])
        self.assertEqual(request.call_count, 3)
        self.assertEqual(request.call_args.kwargs["timeout"], 15)

    @patch("cines.cartelera.open_request", side_effect=AssertionError)
    def test_demo(self, request):
        demo = cartelera.Demo()
        self.assertEqual(len(demo.nearby({})), 2)
        self.assertEqual(len(demo.listings("Madrid", DAY)), 4)
        self.assertEqual(len(demo.listings("Madrid", DAY, "The Last Orbit")), 3)
        self.assertEqual(demo.movie("La ultima orbita")["pelicula_id"], 10)
        releases = demo.releases("Madrid", DAY, "2026-12-14")
        self.assertEqual(len(releases), 6)
        self.assertEqual({row["release"] for row in releases}, {DAY})
        self.assertEqual({row["film_id"] for row in releases}, {10})
