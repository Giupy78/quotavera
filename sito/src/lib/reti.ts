/* I marcatori di una partita finita, per squadra e per giocatore, col minuto:
   "Lautaro Martínez 12', 77' (rig.)". Vengono dal tabellino ESPN, dove ogni
   gol porta la squadra che lo incassa a favore: l'autogol sta quindi dalla
   parte di chi ne approfitta, col nome di chi l'ha fatto e "(aut.)".

   Se i gol del tabellino non tornano col punteggio, o ne manca uno, non si
   mostra niente: meglio nessun nome che un nome sbagliato. */
export type Reti = { casa: string[]; ospite: string[] };

export function reti(
  gol: any[] | null | undefined,
  casaEspn: string | null | undefined,
  golCasa: number,
  golOspite: number,
): Reti | null {
  if (!gol?.length || !casaEspn) return null;
  if (gol.some((g) => !g.marcatore || !g.minuto)) return null;
  const casa = gol.filter((g) => g.squadra === casaEspn);
  const ospite = gol.filter((g) => g.squadra !== casaEspn);
  if (casa.length !== golCasa || ospite.length !== golOspite) return null;
  const perGiocatore = (xs: any[]) => {
    const chi = new Map<string, string[]>();
    for (const g of xs) {
      const t = String(g.tipo ?? "").toLowerCase();
      const nome = g.marcatore + (t.includes("own") ? " (aut.)" : "");
      const minuto = g.minuto + (t.includes("penalty") ? " (rig.)" : "");
      chi.set(nome, [...(chi.get(nome) ?? []), minuto]);
    }
    return [...chi].map(([nome, minuti]) => `${nome} ${minuti.join(", ")}`);
  };
  return { casa: perGiocatore(casa), ospite: perGiocatore(ospite) };
}
