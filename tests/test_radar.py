"""Pruebas de lógica y reglas de datos del radar (sin red)."""
import time
import unittest

from radar.alertas import texto_alerta
from radar.filtros import motivo_descarte
from radar.main import Avisador, ejecutar
from radar.mercado import Mercado, valorar
from radar.modelos import bateria, identificar

CFG_BASE = {
    "factor_reventa": 0.92, "coste_fijo": 8, "coste_pct": 0.05,
    "margen_minimo": 150, "margen_negociacion": 0.15,
}


def anuncio(id_, titulo, precio, desc="", hoja=9447, minutos=5, top=False, ahora=None):
    ahora = ahora or time.time()
    return {
        "id": id_, "title": titulo, "description": desc, "price": {"amount": precio},
        "created_at": (ahora - minutos * 60) * 1000, "web_slug": f"x-{id_}",
        "taxonomy": [{"id": 24200}, {"id": hoja}], "reserved": {"flag": False},
        "is_top_profile": {"flag": top}, "is_refurbished": {"flag": False},
        "has_warranty": {"flag": False}, "location": {"city": "Madrid"},
        "shipping": {"user_allows_shipping": True},
        "images": [{"urls": {"medium": "https://cdn.example/x.jpg"}}],
    }


class TestModelos(unittest.TestCase):
    def test_iphones(self):
        casos = {
            "iPhone 15 Pro Max 256GB titanio": "iphone-15-pro-max|256",
            "IPHONE 13- 128GB COMO NUEVO!": "iphone-13|128",
            "iPhone 14 Pro": "iphone-14-pro",
            "iphone 16e 128 gb": "iphone-16e|128",
            "iPhone Air 256GB": "iphone-air|256",
            "iPhone 13 mini 128GB Con factura": "iphone-13-mini|128",
            "iPhone 17 Pro 1TB": "iphone-17-pro|1024",
        }
        for titulo, clave in casos.items():
            with self.subTest(titulo=titulo):
                self.assertEqual(identificar(titulo, "", "iphone").clave, clave)

    def test_iphone_capacidad_desde_descripcion(self):
        m = identificar("iPhone 15 negro", "Tiene 256 GB y batería al 90%", "iphone")
        self.assertEqual(m.clave, "iphone-15|256")

    def test_iphone_antiguo_o_desconocido(self):
        self.assertIsNone(identificar("iPhone 8 Plus", "", "iphone"))
        self.assertIsNone(identificar("Samsung Galaxy S24", "", "iphone"))

    def test_drones(self):
        self.assertEqual(identificar("DJI Mini 4 Pro Fly More Combo Plus", "", "dron").base, "dji-mini-4-pro-combo")
        self.assertEqual(identificar("Dron DJI Mini 4 Pro con Mando RC2", "", "dron").base, "dji-mini-4-pro")
        self.assertIn("rc", identificar("Dron DJI Mini 4 Pro con Mando RC2", "", "dron").extras)
        self.assertEqual(identificar("DJI Mini 3", "", "dron").base, "dji-mini-3")
        self.assertEqual(identificar("Dji air 2s", "", "dron").base, "dji-air-2s")
        self.assertIsNone(identificar("Dron de juguete con cámara", "", "dron"))

    def test_ipads(self):
        self.assertEqual(identificar('IPad Pro M4, 11", 256GB, WiFi', "", "ipad").clave, "ipad-pro-m4-11|256")
        self.assertEqual(identificar("iPad 10 generación 64GB", "", "ipad").clave, "ipad-base-gen10|64")
        self.assertEqual(identificar("iPad Air M2 128GB", "", "ipad").clave, "ipad-air-m2|128")
        self.assertIsNone(identificar("iPad Pro Apple", "", "ipad"))  # sin chip: no se sabe cuál

    def test_macs(self):
        self.assertEqual(identificar("Mac mini M4 16GB 256GB + Teclado", "", "mac").clave, "mac-mini-m4|ram16|256")
        self.assertEqual(identificar("Apple Mac mini M2 Pro 16GB/512GB (2023)", "", "mac").clave,
                         "mac-mini-m2-pro|ram16|512")
        self.assertEqual(identificar('MacBook Air 15" M2', "", "mac").clave, "macbook-air-m2-15")
        self.assertIsNone(identificar("MacBook Pro 2019 Intel i7", "", "mac"))

    def test_casos_de_la_evaluacion(self):
        casos = [
            ("MacBook Pro M5 1TB", "16 GB memoria unificada, pantalla de 14,2 pulgadas", "mac", "macbook-pro-m5-14|ram16|1024"),
            ("MacBook Air M4 2025", "16GB 256GB SSD", "mac", "macbook-air-m4|ram16|256"),
            ("MAC MINI M6 / 256GB SSD / 16GB RAM", "", "mac", "mac-mini-m6|ram16|256"),
            ("iPhone 18 Pro 512GB", "", "iphone", "iphone-18-pro|512"),
            ("iPhone 11 128GB", "", "iphone", "iphone-11|128"),
            ("iPad Air 4 silver 64gb", "", "ipad", "ipad-air-gen4|64"),
            ("iPad Air 5ª generación", "Chip M1, 64GB", "ipad", "ipad-air-m1|64"),
            ("iPad Apple 6.ª Generación 128GB", "", "ipad", "ipad-base-gen6|128"),
            ("iPad A16 11 128GB", "", "ipad", "ipad-base-a16|128"),
            ("Dron DJI FPV Combo", "", "dron", "dji-fpv-combo"),
        ]
        for t, d, cat, clave in casos:
            with self.subTest(t=t):
                self.assertEqual(identificar(t, d, cat).clave, clave)
        self.assertIsNone(identificar("iPad 10.9 64GB", "", "ipad"))  # 10.9 son pulgadas, no generación

    def test_bateria(self):
        self.assertEqual(bateria("iPhone 13", "Batería al 87%"), 87)
        self.assertEqual(bateria("iPhone 13 bateria 100%", ""), 100)
        self.assertEqual(bateria("iPhone 13", "92% de salud de batería"), 92)
        self.assertIsNone(bateria("iPhone 13", "como nuevo"))


class TestFiltros(unittest.TestCase):
    def test_descartes(self):
        casos = [
            (anuncio("a", "iPhone 14 bloqueado por iCloud", 100), "palabra_prohibida"),
            (anuncio("b", "iPhone 14 pantalla rota", 100), "palabra_prohibida"),
            (anuncio("c", "iPhone 14 para piezas", 100), "palabra_prohibida"),
            (anuncio("d", "Compro iPhone 14", 100), "palabra_prohibida"),
            (anuncio("e", "iPhone 14", 100, top=True), "profesional"),
            (anuncio("f", "iPhone 14", 100, desc="Tienda en Madrid, 12 meses garantía"), "profesional"),
            (anuncio("g", "iPhone 14 128GB", 300), None),
        ]
        for item, esperado in casos:
            with self.subTest(item=item["title"]):
                self.assertEqual(motivo_descarte(item, max_precio=1000), esperado)

    def test_falsos_positivos_de_la_evaluacion(self):
        """Casos reales del 9-dic-2026 que se descartaban sin motivo."""
        buenos = [
            ("iPhone 16 Pro Max 256GB", "Todas sus piezas originales, impecable"),
            ("iPhone 13 Negro", "Nunca fue a reparar, batería 88%"),
            ("iPhone 14 Pro", "Incluye funda y protector de pantalla puesto"),
            ("DJI Neo", "Con hélice de repuesto y protector de hélices"),
            ("MacBook Air M1 13 8GB 256GB", "Sin iCloud ni Buscar mi Mac, listo para usar. Regalo carcasa"),
            ("iPhone 15", "No está bloqueado, libre de fábrica"),
        ]
        for t, d in buenos:
            with self.subTest(t=t):
                self.assertIsNone(motivo_descarte(anuncio("x", t, 300, desc=d), max_precio=1000))
        malos = [
            ("iPhone 14 Pro Max Morado", "Se tiene que cambiar la pantalla para que vaya, no se enciende"),
            ("Mando DJI y 2 baterías para Mini 3 Pro", ""),
            ("Funda iPhone 15 Pro", ""),
            ("iPhone 13", "Bloqueado por iCloud, para piezas"),
        ]
        for t, d in malos:
            with self.subTest(t=t):
                self.assertIsNotNone(motivo_descarte(anuncio("x", t, 300, desc=d), max_precio=1000))

    def test_caro(self):
        self.assertEqual(motivo_descarte(anuncio("x", "MacBook Pro M3", 1500), max_precio=1000), "caro")


class TestMercado(unittest.TestCase):
    def test_mediana_recorta_extremos(self):
        m = Mercado()
        mod = identificar("iPhone 15 128GB", "", "iphone")
        for i, p in enumerate([10, 500, 510, 520, 530, 540, 550, 560, 5000]):
            m.observar(mod, f"id{i}", p)
        clave, med, n = m.mediana(mod, 8)
        self.assertEqual(clave, "iphone-15|128")
        self.assertTrue(500 <= med <= 560)
        self.assertEqual(n, 9)

    def test_sin_muestras_suficientes(self):
        m = Mercado()
        mod = identificar("iPhone 15 128GB", "", "iphone")
        m.observar(mod, "a", 500)
        self.assertIsNone(m.mediana(mod, 8))

    def test_respaldo_sin_capacidad(self):
        m = Mercado()
        for i in range(8):
            m.observar(identificar("iPhone 15", "", "iphone"), f"s{i}", 500)
        clave, _, _ = m.mediana(identificar("iPhone 15 256GB", "", "iphone"), 8)
        self.assertEqual(clave, "iphone-15")

    def test_valoracion_garantiza_margen_minimo(self):
        """Regla de negocio: pagar la oferta máxima siempre deja >= margen mínimo."""
        for precio in range(100, 900, 7):
            v = valorar(precio, 800, 20, "k", CFG_BASE)
            if v.tipo == "nada":
                continue
            reventa = 800 * 0.92
            margen_al_max = reventa - v.oferta_maxima - (8 + v.oferta_maxima * 0.05)
            self.assertGreaterEqual(margen_al_max, 150 - 5, (precio, v))  # ±5 por redondeo
            self.assertLessEqual(v.oferta_inicial, v.oferta_maxima)
            self.assertLessEqual(v.oferta_maxima, max(precio, v.oferta_maxima))

    def test_tipos(self):
        self.assertEqual(valorar(400, 800, 20, "k", CFG_BASE).tipo, "chollo")
        self.assertEqual(valorar(600, 800, 20, "k", CFG_BASE).tipo, "negociar")
        self.assertEqual(valorar(780, 800, 20, "k", CFG_BASE).tipo, "nada")


class TestLiquidez(unittest.TestCase):
    DIA = 86400

    def test_desaparece_rapido_y_lento(self):
        from radar.liquidez import Liquidez
        t0 = 1_000_000_000
        liq = Liquidez()
        for i in range(6):                       # 6 se venden en ~3 días
            liq.seguir(f"r{i}", "iphone-15", t0, t0)
        for i in range(4):                       # 4 siguen a la venta a los 20 días
            liq.seguir(f"l{i}", "iphone-15", t0, t0)
        for i in range(6):
            liq.resultado(f"r{i}", False, t0 + 3 * self.DIA)
        for i in range(4):
            liq.resultado(f"l{i}", True, t0 + 20 * self.DIA)
        v = liq.velocidad("iphone-15", t0 + 20 * self.DIA)
        self.assertEqual(v.muestras, 10)
        self.assertAlmostEqual(v.pct_14, 0.6)
        self.assertEqual(v.mediana_dias, 3.0)

    def test_programacion_de_revisiones(self):
        from radar.liquidez import Liquidez
        t0 = 1_000_000_000
        liq = Liquidez()
        liq.seguir("a", "k", t0, t0)
        self.assertEqual(liq.pendientes(t0 + 3600, 8), [])           # aún no toca
        self.assertEqual(liq.pendientes(t0 + self.DIA, 8), ["a"])    # al día siguiente sí
        liq.seguir("a", "k", t0, t0 + self.DIA)                       # visto vivo en una búsqueda
        self.assertEqual(liq.pendientes(t0 + self.DIA + 60, 8), [])  # se aplaza la revisión
        liq.resultado("a", True, t0 + 31 * self.DIA)                  # 30 días sin venderse
        self.assertEqual(liq.cerrados["k"], [[31.0, False]])

    def test_limite_por_modelo(self):
        from radar.liquidez import Liquidez, MAX_POR_MODELO
        liq = Liquidez()
        for i in range(MAX_POR_MODELO + 10):
            liq.seguir(str(i), "k", 0, 0)
        self.assertEqual(len(liq.seg), MAX_POR_MODELO)


class ClienteFalso:
    def __init__(self, por_keyword):
        self.por_keyword = por_keyword
        self.peticiones = 0

    def buscar(self, keywords, **_):
        self.peticiones += 1
        return iter(self.por_keyword.get(keywords, []))


CFG = CFG_BASE | {
    "margen_minimo": {"iphone": 150, "dron": 150, "ipad": 150, "mac": 150},
    "max_precio_compra": 1000, "max_horas_anuncio": 3, "muestras_minimas": 8,
    "precio_sospechoso": 0.4, "hora_resumen": 99,
    "busquedas": [{"categoria": "iphone", "keywords": "iphone", "subcategorias": [9447], "min": 150, "paginas": 1}],
}


class TestPasadaCompleta(unittest.TestCase):
    def setUp(self):
        self.ahora = time.time()
        self.estado = {}
        historicos = [anuncio(f"h{i}", "iPhone 15 Pro 256GB", 700 + i * 5, minutos=600, ahora=self.ahora)
                      for i in range(10)]
        ejecutar(CFG, self.estado, ClienteFalso({"iphone": historicos}), Avisador(None),
                 ahora=self.ahora)

    def pasar(self, items):
        av = Avisador(None)
        av.tg = None
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            ejecutar(CFG, self.estado, ClienteFalso({"iphone": items}), av, ahora=self.ahora)
        return av.enviados

    def test_los_antiguos_no_generan_alerta_y_dan_precio(self):
        self.assertIn("iphone-15-pro|256", self.estado["precios"])

    def test_chollo_genera_alerta_una_sola_vez(self):
        item = anuncio("nuevo", "iPhone 15 Pro 256GB", 400, desc="Batería 90%", ahora=self.ahora)
        enviados = self.pasar([item])
        self.assertEqual(len(enviados), 1)
        self.assertIn("CHOLLO", enviados[0])
        self.assertIn("Batería 90%", enviados[0])
        self.assertEqual(self.pasar([item]), [])  # ya visto

    def test_profesional_y_averiados_no_alertan(self):
        items = [anuncio("p", "iPhone 15 Pro 256GB", 400, top=True, ahora=self.ahora),
                 anuncio("r", "iPhone 15 Pro 256GB pantalla rota", 300, ahora=self.ahora)]
        self.assertEqual(self.pasar(items), [])

    def test_precio_normal_no_alerta(self):
        self.assertEqual(self.pasar([anuncio("n", "iPhone 15 Pro 256GB", 720, ahora=self.ahora)]), [])

    def test_precio_absurdo_es_sospechoso(self):
        self.assertEqual(self.pasar([anuncio("s", "iPhone 15 Pro 256GB", 150, ahora=self.ahora)]), [])
        self.assertEqual(self.estado["dia"]["descartes"].get("precio_sospechoso"), 1)

    def test_anuncio_borrado_no_se_avisa(self):
        """Caso real 9-dic-2026: alerta de un anuncio que ya daba 404 al abrirlo."""
        class ClienteBorrado(ClienteFalso):
            def detalle(self, _id):
                return None
        av = Avisador(None)
        item = anuncio("borrado", "iPhone 15 Pro 256GB", 400, ahora=self.ahora)
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            ejecutar(CFG, self.estado, ClienteBorrado({"iphone": [item]}), av, ahora=self.ahora)
        self.assertEqual(av.enviados, [])
        self.assertEqual(self.estado["dia"]["descartes"].get("ya_no_existe"), 1)

    def test_ficha_anade_interesados_y_aviso_estafa(self):
        class ClienteVivo(ClienteFalso):
            def detalle(self, _id):
                return {"counters": {"views": 40, "conversations": 3},
                        "type_attributes": {"condition": {"value": "as_good_as_new"}}}
        av = Avisador(None)
        item = anuncio("vivo", "iPhone 15 Pro 256GB", 400, ahora=self.ahora)
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            ejecutar(CFG, self.estado, ClienteVivo({"iphone": [item]}), av, ahora=self.ahora)
        self.assertEqual(len(av.enviados), 1)
        self.assertIn("3 ya le han escrito", av.enviados[0])
        self.assertIn("como nuevo", av.enviados[0])
        self.assertIn("posible estafa", av.enviados[0])  # 400 frente a ~720 de mercado

    def test_entrega_mallorca(self):
        """El usuario vive en Mallorca: envío desde cualquier sitio, o en mano solo en la isla."""
        def item(id_, cp, envio):
            x = anuncio(id_, "iPhone 15 Pro 256GB", 400, ahora=self.ahora)
            x["location"] = {"city": "X", "postal_code": cp}
            x["shipping"] = {"user_allows_shipping": envio}
            return x
        self.assertEqual(len(self.pasar([item("palma", "07001", False)])), 1)
        self.assertIn("Mallorca", self.pasar([item("inca", "07300", False)])[0])
        self.assertEqual(self.pasar([item("madrid", "28001", False)]), [])
        self.assertEqual(self.pasar([item("ibiza", "07800", False)]), [])
        self.assertEqual(len(self.pasar([item("bcn", "08001", True)])), 1)
        self.assertEqual(self.estado["dia"]["descartes"].get("en_mano_fuera_de_mallorca"), 2)

    def test_modelo_que_se_vende_lento_no_alerta(self):
        liq = self.estado["liquidez"]
        liq.setdefault("cerrados", {})["iphone-15-pro"] = [[25.0, True]] * 6 + [[3.0, True]] * 2
        self.assertEqual(self.pasar([anuncio("lento", "iPhone 15 Pro 256GB", 400, ahora=self.ahora)]), [])
        self.assertEqual(self.estado["dia"]["descartes"].get("se_vende_lento"), 1)

    def test_modelo_rapido_muestra_velocidad(self):
        liq = self.estado["liquidez"]
        liq.setdefault("cerrados", {})["iphone-15-pro"] = [[4.0, True]] * 8 + [[30.0, False]] * 2
        enviados = self.pasar([anuncio("rapido", "iPhone 15 Pro 256GB", 400, ahora=self.ahora)])
        self.assertEqual(len(enviados), 1)
        self.assertIn("80 %", enviados[0])
        self.assertIn("~4 días", enviados[0])

    def _rss(self, entradas):
        import email.utils
        fecha = email.utils.formatdate(self.ahora - 600)
        items = "".join(
            f'<item><pepper:merchant name="{t}" price="{p}"/><title><![CDATA[{tit}]]></title>'
            f'<link>https://www.chollometro.com/ofertas/x-{i}</link><guid>g{i}</guid><pubDate>{fecha}</pubDate></item>'
            for i, (tit, t, p) in enumerate(entradas))
        return (f'<?xml version="1.0"?><rss xmlns:pepper="http://www.pepper.com/rss" '
                f'xmlns:media="http://search.yahoo.com/mrss/"><channel>{items}</channel></rss>').encode()

    def test_ofertas_de_tienda(self):
        cfg = CFG | {"tiendas": {"activo": True, "margen_minimo": 60, "coste_fijo": 5, "max_precio": 1500}}
        rss = self._rss([
            ("Apple iPhone 15 Pro 256GB Titanio", "Amazon", "520,00€"),        # mercado ~720 → margen ~137
            ("Apple iPhone 15 Pro 256GB", "MediaMarkt", "699€"),                # sin margen
            ("Funda Apple iPhone 15 Pro MagSafe", "Amazon", "19,99€"),          # accesorio
            ("iPhone 15 Pro 256GB reacondicionado", "Back Market", "400€"),     # no es nuevo
            ("iPhone 15 Pro 256GB", "AliExpress", "300€"),                       # tienda excluida
            ("LEGO Icons Casco de Sauron", "Amazon", "50€"),                     # no es de lo nuestro
        ])
        av = Avisador(None)
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            ejecutar(cfg, self.estado, ClienteFalso({}), av, ahora=self.ahora, descargar_rss=lambda url: rss)
        self.assertEqual(len(av.enviados), 1)
        self.assertIn("OFERTA EN TIENDA", av.enviados[0])
        self.assertIn("Amazon", av.enviados[0])
        self.assertIn("30 días", av.enviados[0])
        # Repetir la misma pasada no repite el aviso
        av2 = Avisador(None)
        with contextlib.redirect_stdout(io.StringIO()):
            ejecutar(cfg, self.estado, ClienteFalso({}), av2, ahora=self.ahora, descargar_rss=lambda url: rss)
        self.assertEqual(av2.enviados, [])

    def test_fallo_de_chollometro_no_tumba_el_radar(self):
        cfg = CFG | {"tiendas": {"activo": True, "margen_minimo": 60, "coste_fijo": 5, "max_precio": 1500}}
        def roto(url):
            raise OSError("sin red")
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            ejecutar(cfg, self.estado, ClienteFalso({}), Avisador(None), ahora=self.ahora, descargar_rss=roto)

    def test_wallapop_bloqueado_no_apaga_las_tiendas(self):
        """Del 10 al 17 de diciembre un 403 cortaba la pasada antes de mirar Chollómetro."""
        from radar.wallapop import Bloqueado
        cfg = CFG | {"tiendas": {"activo": True, "margen_minimo": 60, "coste_fijo": 5, "max_precio": 1500}}
        rss = self._rss([("Apple iPhone 15 Pro 256GB Titanio", "Amazon", "520,00€")])
        intentos = []

        class ClienteBloqueado:
            def buscar(self, *a, **k):
                intentos.append(1)
                raise Bloqueado("HTTP 403")
                yield
        import io, contextlib
        av = Avisador(None)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            for i in range(6):
                ejecutar(cfg, self.estado, ClienteBloqueado(), av, ahora=self.ahora + i * 900,
                         descargar_rss=lambda url: rss)
            self.assertEqual(len(intentos), 3)  # al tercer rechazo deja de insistir
            self.assertEqual(sum("OFERTA EN TIENDA" in t for t in av.enviados), 1)
            self.assertEqual(sum("no deja entrar" in t for t in av.enviados), 1)
            ejecutar(cfg, self.estado, ClienteBloqueado(), av, ahora=self.ahora + 14 * 3600,
                     descargar_rss=lambda url: rss)
            self.assertEqual(len(intentos), 4)
            self.assertEqual(sum("no deja entrar" in t for t in av.enviados), 1)
            ejecutar(cfg, self.estado, ClienteFalso({}), av, ahora=self.ahora + 27 * 3600,
                     descargar_rss=lambda url: rss)
        self.assertNotIn("bloqueo", self.estado)  # si vuelve a dejar entrar, todo normal

    def test_precio_euros(self):
        from radar.tiendas import precio_eur
        self.assertEqual(precio_eur("1.299,00€"), 1299.0)
        self.assertEqual(precio_eur("75,69€"), 75.69)
        self.assertEqual(precio_eur("50€"), 50.0)
        self.assertIsNone(precio_eur("GRATIS"))

    def test_alerta_respeta_limite_caption(self):
        item = anuncio("c", "iPhone 15 Pro 256GB " + "x" * 200, 400, desc="y" * 3000, ahora=self.ahora)
        mod = identificar(item["title"], item["description"], "iphone")
        v = valorar(400, 720, 10, mod.clave, CFG_BASE)
        self.assertLessEqual(len(texto_alerta(item, mod, v, 90, self.ahora)), 1024)


if __name__ == "__main__":
    unittest.main()
