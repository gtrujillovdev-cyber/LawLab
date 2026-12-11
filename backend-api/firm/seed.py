"""Seed de demostración 100% ficticio e idempotente (fase 1).

Crea el despacho demo con un usuario por rol y expedientes ficticios en
varios estados procesales. La contraseña demo es solo para local y está
documentada en docs/ALFA.md / docs/SESIONES.md; nunca usar con datos
reales. Ejecutar: python -m firm.seed  (desde backend-api/)
"""
from . import store
from .security import hash_password

DEMO_PASSWORD = "demo1234"
DEMO_USERS = [
    ("abogado@demo.lawlab", "Lucía Ferrer (demo)", "abogado"),
    ("equipo@demo.lawlab", "Marcos Ruiz (demo)", "equipo"),
    ("admin@demo.lawlab", "Carmen Sanz (demo)", "administracion"),
    ("cliente@demo.lawlab", "Ana Beltrán (demo)", "cliente"),
]


def seed_demo(conn=None) -> dict:
    own = conn is None
    conn = conn or store.connect()
    try:
        firm = store.get_firm_by_slug(conn, "demo")
        if firm:
            return {"firm": firm, "created": False}
        firm = store.create_firm(conn, "demo", "Despacho Demo Laboral")
        fid = firm["id"]

        clients = [
            store.create_party(conn, fid, "cliente", "Ana Beltrán (ficticia)",
                               "ana@ejemplo.invalid", "", "Cliente de demostración."),
            store.create_party(conn, fid, "cliente", "Jorge Paredes (ficticio)"),
            store.create_party(conn, fid, "cliente", "Marta Ibáñez (ficticia)"),
        ]
        opposing = [
            store.create_party(conn, fid, "contraria", "Logística Sur S.L. (ficticia)"),
            store.create_party(conn, fid, "contraria", "Hostelería Vega S.A. (ficticia)"),
            store.create_party(conn, fid, "contraria", "Talleres Ronda S.L. (ficticia)"),
        ]
        users = {}
        for email, name, role in DEMO_USERS:
            party_id = clients[0]["id"] if role == "cliente" else None
            users[role] = store.create_user(
                conn, fid, email, name, role, hash_password(DEMO_PASSWORD), party_id)

        specs = [
            ("Despido disciplinario — Ana Beltrán", "despido", "revision", 0, 0,
             "Carta de despido recibida; pendiente revisión del abogado."),
            ("Reclamación de cantidad — Jorge Paredes", "cantidad", "estudio", 1, 1,
             "Nóminas por revisar; horas extra sin abonar."),
            ("Despido objetivo — Marta Ibáñez", "despido", "conciliacion", 2, 2,
             "Papeleta presentada; esperando fecha de conciliación."),
            ("Consulta inicial — Ana Beltrán", "otro", "intake", 0, 1,
             "Primera llamada registrada; falta documentación."),
            ("Demanda por despido — Jorge Paredes", "despido", "demanda", 1, 0,
             "Demanda redactada en borrador para revisión y firma."),
            ("Acuerdo cerrado — Marta Ibáñez", "cantidad", "cerrado", 2, 1,
             "Acuerdo en conciliación; expediente archivado."),
        ]
        for title, mtype, status, ci, oi, summary in specs:
            matter = store.create_matter(
                conn, fid, title, mtype, status,
                client_party_id=clients[ci]["id"],
                opposing_party_id=opposing[oi]["id"],
                responsible_user_id=users["abogado"]["id"],
                summary=summary,
                team_user_ids=[users["equipo"]["id"]],
            )
            store.add_activity(conn, fid, matter["id"], users["equipo"]["id"],
                               "intake", "Expediente creado (demo)",
                               "Alta ficticia para demostración de la fase 1.")
            store.create_document(
                conn, fid, matter["id"], users["equipo"]["id"],
                "Documento inicial (demo)", "otro", "demo.txt",
                "Contenido ficticio de demostración. Sin datos reales.")
        store.audit(conn, fid, users["abogado"]["id"], "seed", "firm", fid,
                    "Seed demo ficticio creado")
        conn.commit()
        return {"firm": firm, "created": True}
    finally:
        if own:
            conn.close()


if __name__ == "__main__":
    result = seed_demo()
    print("Seed demo:", "creado" if result["created"] else "ya existía",
          "-", result["firm"]["name"])
    for email, name, role in DEMO_USERS:
        print(f"  {role}: {email} / {DEMO_PASSWORD}")
