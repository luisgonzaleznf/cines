package app

import (
	"context"
	"fmt"
	"io"
	"os"

	"github.com/mugar123/cines/internal/google"
)

func calendar(ctx context.Context, w io.Writer, args []string) error {
	usage := fmt.Errorf("uso: cines calendario conectar RUTA_JSON | estado | desconectar")
	if len(args) == 0 {
		return usage
	}
	external := os.Getenv("CINES_GOOGLE_TOKEN") != ""
	switch args[0] {
	case "conectar":
		if len(args) != 2 {
			return usage
		}
		if err := google.ConnectCalendar(ctx, args[1], w); err != nil {
			return err
		}
		fmt.Fprintln(w, "Calendario conectado. Usa --agenda para comprobar tu disponibilidad.")
	case "estado":
		if len(args) != 1 {
			return usage
		}
		linked, err := google.CalendarStatus()
		if err != nil {
			return err
		}
		if linked {
			fmt.Fprintln(w, "Hay una autorización en el llavero. La consulta de estado es local.")
		} else {
			fmt.Fprintln(w, "Sin cuenta guardada en el llavero.")
		}
	case "desconectar":
		if len(args) != 1 {
			return usage
		}
		if err := google.DisconnectCalendar(ctx); err != nil {
			return err
		}
		fmt.Fprintln(w, "No quedan credenciales de CINES en el llavero.")
	default:
		return usage
	}
	if external {
		fmt.Fprintln(w, "CINES_GOOGLE_TOKEN está definido y tiene prioridad para --agenda. Desconectar no cambia esa variable.")
	}
	return nil
}
