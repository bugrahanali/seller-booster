"""apify/e-commerce-scraping-tool aktörünün desteklediği marketplace listesi
(actor'ün input şemasından `marketplaces` alanının enum değerleri, 2026-09-24 itibarıyla)."""

MARKETPLACES = [
    "www.academy.com", "www.ae.com", "www.albertsons.com", "www.aldi.co.uk",
    "www.alibaba.com", "allegro.pl", "allegro.sk", "allegro.cz", "www.alza.cz",
    "www.alza.sk", "www.alza.hu", "www.alza.at", "www.alza.de", "www.amazon.ae",
    "www.amazon.ca", "www.amazon.cn", "www.amazon.co.jp", "www.amazon.co.uk",
    "www.amazon.com", "www.amazon.com.au", "www.amazon.com.be", "www.amazon.com.br",
    "www.amazon.com.mx", "www.amazon.com.sg", "www.amazon.com.tr", "www.amazon.de",
    "www.amazon.eg", "www.amazon.es", "www.amazon.fr", "www.amazon.ie",
    "www.amazon.in", "www.amazon.it", "www.amazon.nl", "www.amazon.pl",
    "www.amazon.sa", "www.amazon.se", "www.anthropologie.com", "www.ao.com",
    "www.argos.co.uk", "www.ariat.com", "www.asda.com", "www.ashleyfurniture.com",
    "www.autozone.com", "www.barnesandnoble.com", "www.basspro.com",
    "www.bestbuy.com", "www.bestbuy.ca", "www.bjs.com", "www.bloomingdales.com",
    "www.bluemercury.com", "www.bol.com", "www.boots.com", "www.cdiscount.com",
    "www.chewy.com", "www.coles.com.au", "www.coop.co.uk", "www.costco.com",
    "www.costco.ca", "www.cvs.com", "www.dickssportinggoods.com", "www.ebay.com",
    "www.ebay.co.uk", "www.ebay.de", "www.ebay.fr", "www.ebay.it", "www.ebay.es",
    "www.ebay.com.au", "www.ebay.ca", "www.galaxus.ch", "www.goofish.com",
    "www.grainger.ca", "www.grainger.com", "www.harborfreight.com",
    "www.hepsiburada.com", "www.homedepot.com", "www.iceland.co.uk",
    "www.idealo.at", "www.idealo.co.uk", "www.idealo.de", "www.idealo.es",
    "www.idealo.fr", "www.idealo.it", "www.ikea.com", "www.jcrew.com",
    "www.johnlewis.com", "www.kaufland.de", "www.kaufland.cz", "www.kaufland.sk",
    "www.kaufland.pl", "www.kaufland.at", "www.kaufland.it", "www.kaufland.fr",
    "www.kohls.com", "www.levi.com", "www.lidl.co.uk", "www.lowes.com",
    "www.macys.com", "www.marksandspencer.com", "www.mediamarkt.de",
    "www.meijer.com", "www.menswearhouse.com", "www.mercadolibre.com.ar",
    "www.mercadolibre.com.bo", "www.mercadolivre.com.br", "www.mercadolibre.cl",
    "www.mercadolibre.com.co", "www.mercadolibre.co.cr", "www.mercadolibre.com.do",
    "www.mercadolibre.com.ec", "www.mercadolibre.com.gt", "www.mercadolibre.com.hn",
    "www.mercadolibre.com.mx", "www.mercadolibre.com.ni", "www.mercadolibre.com.pa",
    "www.mercadolibre.com.py", "www.mercadolibre.com.pe", "www.mercadolibre.com.sv",
    "www.mercadolibre.com.uy", "www.mercadolibre.com.ve", "groceries.morrisons.com",
    "www.mscdirect.com", "www.newegg.com", "www.next.co.uk", "www.noon.com",
    "www.nordstrom.com", "www.ocado.com", "www.petco.com", "www.sainsburys.co.uk",
    "www.saloncentric.com", "www.sephora.com", "www.smythstoys.com",
    "www.spacenk.com", "www.staples.ca", "www.staples.com", "www.superdrug.com",
    "www.takealot.com", "www.target.com", "www.tesco.com", "www.trendyol.com",
    "www.uline.ca", "www.uline.com", "www.ulta.com", "www.waitrose.com",
    "www.walgreens.com", "www.walmart.com", "www.walmart.ca", "www.wayfair.com",
]

# En sık kullanılması muhtemel olanlar üstte gösterilsin diye kısa öncelik listesi
PRIORITY_MARKETPLACES = [
    "www.trendyol.com", "www.hepsiburada.com", "www.amazon.com", "www.amazon.co.uk",
    "www.amazon.de", "www.ebay.com", "www.walmart.com", "www.noon.com",
]


def ordered_marketplaces() -> list[str]:
    rest = [m for m in MARKETPLACES if m not in PRIORITY_MARKETPLACES]
    return PRIORITY_MARKETPLACES + rest
