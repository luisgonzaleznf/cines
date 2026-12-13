package app

import (
	"context"
	"fmt"
	"strings"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/mugar123/cines/internal/cartelera"
	"github.com/mugar123/cines/internal/planes"
)

type ticketInput struct {
	planes.Place
	Film     string `json:"pelicula" jsonschema:"Título completo de la película."`
	ID       int    `json:"pelicula_id,omitempty" jsonschema:"Verifica el identificador de la película si lo conoces."`
	Cinema   string `json:"cine,omitempty" jsonschema:"Parte del nombre del cine."`
	CinemaID int    `json:"cine_id,omitempty" jsonschema:"Identificador del cine para elegir un pase."`
	Date     string `json:"fecha,omitempty" jsonschema:"Día local del pase. Por defecto hoy."`
	Time     string `json:"hora,omitempty" jsonschema:"Hora local exacta HH:MM."`
	Format   string `json:"formato,omitempty" jsonschema:"Etiquetas requeridas separadas por coma, por ejemplo VOSE,IMAX."`
}
type linkResult struct {
	Source  string           `json:"fuente"`
	Status  string           `json:"estado"`
	URL     string           `json:"entrada,omitempty"`
	Count   int              `json:"total_encontrado"`
	Options []planes.Session `json:"sesiones"`
	Notices []string         `json:"avisos,omitempty"`
}

func (a App) registerTickets(srv *mcp.Server) {
	mcp.AddTool(srv, &mcp.Tool{
		Name: "get_ticket_link", Description: "Devuelve el enlace de taquilla validado de un único pase de película. Si hay varias opciones pide elegir cine_id, hora o formato. No abre enlaces, reserva ni compra. Algunos enlaces son de afiliación.",
		Annotations: &mcp.ToolAnnotations{ReadOnlyHint: true},
	}, func(ctx context.Context, _ *mcp.CallToolRequest, in ticketInput) (*mcp.CallToolResult, linkResult, error) {
		data, err := a.ticket(ctx, in)
		return nil, data, err
	})
}

func (a App) ticket(ctx context.Context, in ticketInput) (linkResult, error) {
	in.Film = strings.TrimSpace(in.Film)
	if planes.Key(in.Film) == "" || in.ID < 0 || in.CinemaID < 0 || (in.Cinema != "" && planes.Key(in.Cinema) == "") {
		return linkResult{}, fmt.Errorf("indica el título de la película y filtros válidos")
	}
	if in.Time != "" {
		if t, err := time.Parse("15:04", in.Time); err != nil || t.Format("15:04") != in.Time {
			return linkResult{}, fmt.Errorf("usa hora HH:MM")
		}
	}
	q := planes.Query{Place: in.Place, Film: in.Film, Cinema: in.Cinema, From: in.Time, To: in.Time, Date: in.Date, Format: in.Format}
	if in.CinemaID > 0 {
		q.CinemaIDs = []int{in.CinemaID}
	}
	if in.ID > 0 {
		q.FilmIDs = []int{in.ID}
	}
	result, err := a.searchAll(ctx, q)
	if err != nil {
		return linkResult{}, err
	}
	return selectTicket(result, in), nil
}

func selectTicket(data planes.Result, in ticketInput) linkResult {
	out := linkResult{Source: data.Source, Status: "sin_sesiones", Options: []planes.Session{}, Notices: data.Notices}
	var link string
	for _, s := range data.Sessions {
		if (in.CinemaID > 0 && in.CinemaID != s.CinemaID) || (in.ID > 0 && in.ID != s.ID) {
			continue
		}
		out.Count++
		link, s.URL = s.URL, ""
		if len(out.Options) < 10 {
			out.Options = append(out.Options, s)
		}
	}
	switch {
	case out.Count > 1:
		out.Status = "varias_sesiones"
		out.Notices = append(out.Notices, "Se muestran hasta diez opciones. Elige un cine, hora y versión antes de pedir el enlace.")
	case out.Count == 1 && cartelera.ValidTicket(link):
		out.Status = "disponible"
		out.URL = link
	case out.Count == 1:
		out.Status = "sin_enlace"
	}
	return out
}
