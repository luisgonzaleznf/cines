package app

import (
	"context"
	"fmt"
	"io"
	"os"
	"os/exec"
	"regexp"
	"runtime"
	"strings"
	"time"

	"github.com/mugar123/cines/internal/planes"
)

// Match the complete provider URL, including its origin. Never pass arbitrary
// query strings, escaped path segments or fragments to a system opener.
var ticketLink = regexp.MustCompile(`^https://www\.carteleracines\.es/tickets/click/[a-zA-Z0-9_-]+(/[a-zA-Z0-9_-]+)*/?$`)

type ticketResult struct {
	planes.Result
	Opened  bool   `json:"abierto"`
	Message string `json:"mensaje"`
}

func (a App) openTicket(ctx context.Context, w io.Writer, q planes.Query, at string, browser *bool) error {
	if strings.TrimSpace(q.Film) == "" {
		return usageErrorf("indica la película para buscar entradas")
	}
	if at != "" {
		if _, err := time.Parse("15:04", at); err != nil || len(at) != 5 {
			return usageErrorf("usa --time HH:MM en la hora local del cine")
		}
		if q.From != "" && at < q.From || q.To != "" && at > q.To {
			return usageErrorf("--time está fuera del intervalo solicitado")
		}
		// Apply the exact time before the planner truncates the results.
		q.From, q.To = at, at
	}
	data, err := a.search(ctx, q, false)
	if err != nil {
		return err
	}
	return writeTicket(ctx, w, data, browser, launchTicket)
}

func writeTicket(ctx context.Context, w io.Writer, data planes.Result, browser *bool, launch func(context.Context, string) error) error {
	out := ticketResult{Result: data}
	for i, s := range out.Sessions {
		if !ticketLink.MatchString(s.URL) {
			out.Sessions[i].URL = ""
		}
	}
	switch {
	case out.Found == 0:
		out.Message = "No hay sesiones que coincidan con los filtros."
	case out.Found != 1 || len(out.Sessions) != 1:
		out.Message = "Hay varias sesiones. Elige un pase con --cinema y --time HH:MM."
	case out.Sessions[0].URL == "":
		out.Message = "La sesión no tiene un enlace de entrada válido del proveedor."
	default:
		out.Message = "Enlace disponible en sesiones[0].entrada."
		if (browser != nil && *browser) || (browser == nil && ticketTerminal(w)) {
			if err := launch(ctx, out.Sessions[0].URL); err != nil {
				out.Message = "No se pudo abrir el navegador. Usa el enlace de entrada."
				if writeErr := encode(w, out); writeErr != nil {
					return writeErr
				}
				return fmt.Errorf("no se pudo abrir el navegador: %w", err)
			}
			out.Opened = true
			out.Message = "Se ha solicitado abrir el enlace. No se ha comprado ninguna entrada."
		}
	}
	return encode(w, out)
}

func ticketTerminal(w io.Writer) bool {
	f, ok := w.(*os.File)
	if !ok {
		return false
	}
	info, err := f.Stat()
	if err != nil || info.Mode()&os.ModeCharDevice == 0 {
		return false
	}
	test := exec.Command("/bin/test", "-t", "1")
	test.Stdout = f
	return test.Run() == nil
}

func launchTicket(ctx context.Context, link string) error {
	var cmd *exec.Cmd
	switch runtime.GOOS {
	case "darwin":
		cmd = exec.CommandContext(ctx, "open", link)
	default:
		cmd = exec.CommandContext(ctx, "xdg-open", link)
	}
	return cmd.Run()
}
