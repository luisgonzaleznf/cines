package precios

import (
	"encoding/xml"
	"regexp"
	"strconv"
	"strings"
	"time"
)

// Decode only the expected table/list following the non-member heading.
// A missing section must not fall through to mobile, club or children's rates.
func section(page, heading, tag string, dest any) bool {
	_, tail, ok := strings.Cut(page, heading)
	if !ok {
		return false
	}
	before, body, ok := strings.Cut(tail, "<"+tag)
	if !ok || strings.Contains(before, "<h") {
		return false
	}
	body, _, ok = strings.Cut(body, "</"+tag+">")
	if !ok || strings.Contains(body, "<"+tag) {
		return false
	}
	dec := xml.NewDecoder(strings.NewReader("<" + tag + body + "</" + tag + ">"))
	dec.Strict = false
	dec.AutoClose = xml.HTMLAutoClose
	dec.Entity = xml.HTMLEntity
	return dec.Decode(dest) == nil
}

var euroRE = regexp.MustCompile(`^[1-9][0-9]?[,.][0-9]{2}\s*€$`)

func euros(text string) float64 {
	text = strings.TrimSpace(text)
	if !euroRE.MatchString(text) {
		return 0
	}
	amount := strings.TrimSpace(strings.TrimSuffix(text, "€"))
	v, _ := strconv.ParseFloat(strings.Replace(amount, ",", ".", 1), 64)
	return v
}

func renoir(page string, d time.Weekday) rates {
	var table struct {
		Rows []struct {
			Cells []struct {
				Text  string `xml:",chardata"`
				Badge string `xml:"span"`
			} `xml:"td"`
		} `xml:"tbody>tr"`
	}
	if !section(page, ">Precios para no socios</h5>", "table", &table) || len(table.Rows) < 4 {
		return rates{}
	}
	head := table.Rows[0].Cells
	if len(head) != 5 || head[1].Text != "NOMBRE" || head[2].Text != "VALIDEZ" || head[3].Text != "TAQUILLA" || head[4].Text != "PILLALAS.COM" {
		return rates{}
	}
	// Require both the label and its validity. Only the box-office column
	// is comparable here, without online, membership or group discounts.
	var work, audience, weekend float64
	for _, row := range table.Rows[1:] {
		c := row.Cells
		if len(c) != 5 {
			return rates{}
		}
		if c[0].Text != "" || c[0].Badge != "" {
			continue
		}
		switch {
		case c[1].Text == "Laboral" && c[2].Text == "Martes y Jueves. No festivos" && work == 0:
			work = euros(c[3].Text)
		case c[1].Text == "Día del espectador" && c[2].Text == "Lunes y Miércoles no festivos" && audience == 0:
			audience = euros(c[3].Text)
		case c[1].Text == "Fin de semana y festivos" && c[2].Text == "Viernes, Sábado, Domingo y festivos" && weekend == 0:
			weekend = euros(c[3].Text)
		default:
			return rates{}
		}
	}
	if work == 0 || audience == 0 || weekend == 0 {
		return rates{}
	}
	r := rates{ordinary: weekend, holiday: weekend, conditions: "Taquilla Renoir. Lunes y miércoles no festivos, día del espectador. Martes y jueves no festivos, tarifa laboral. De viernes a domingo y festivos, tarifa de fin de semana. Se excluyen pases especiales y descuentos de internet."}
	switch d {
	case time.Monday, time.Wednesday:
		r.ordinary = audience
	case time.Tuesday, time.Thursday:
		r.ordinary = work
	}
	return r
}

func verdi(page string, d time.Weekday) rates {
	var list struct {
		Items []struct {
			Name   string   `xml:"dt"`
			Values []string `xml:"dd"`
		} `xml:"div"`
	}
	if !section(page, ">Precio ordinario</h2>", "dl", &list) || len(list.Items) != 4 {
		return rates{}
	}
	// The first dd is the published ordinary price. Additional dd entries
	// describe card discounts or other conditions.
	labels := []string{"Lunes", "Martes a viernes", "Sábados, domingos y festivos", "Matinales"}
	var values [3]float64
	for i, item := range list.Items {
		if item.Name != labels[i] || len(item.Values) == 0 {
			return rates{}
		}
		if i < len(values) {
			values[i] = euros(item.Values[0])
			if values[i] == 0 {
				return rates{}
			}
		}
	}
	if notes := list.Items[3].Values; len(notes) != 2 || notes[1] != "excepto los lunes" {
		return rates{}
	}
	r := rates{ordinary: values[2], holiday: values[2], conditions: "Precio ordinario Verdi. Tarifas de lunes, de martes a viernes y de fin de semana o festivo. Se excluyen descuentos con carné. Las matinales tienen tarifa propia excepto los lunes. Prevalece el importe al comprar."}
	if d == time.Monday {
		r.ordinary = values[0]
	} else if d >= time.Tuesday && d <= time.Friday {
		r.ordinary = values[1]
	}
	return r
}
