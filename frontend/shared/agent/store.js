// Bewahrt eine Aufnahme im Browser auf, bis sie sicher beim Server ist (F17). Bricht auf der
// Baustelle das Netz weg, geht so nichts verloren – auch nicht, wenn die Seite neu lädt.
// Je Konto höchstens eine Aufnahme; nach dem Senden oder Löschen ist sie weg.
// IndexedDB ist die kleine Datenbank des Browsers; localStorage kann keine Tonaufnahmen.

const DATABASE = "timbertalk-agent";
const TABLE = "recordings";

// Geht IndexedDB nicht (z. B. privates Fenster), bleibt die Aufnahme bis zum Neuladen hier.
const memory = new Map();

function open() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(TABLE);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

// Führt eine Aktion auf der Tabelle aus und gibt ihr Ergebnis zurück.
async function run(mode, action) {
  const database = await open();
  try {
    return await new Promise((resolve, reject) => {
      const transaction = database.transaction(TABLE, mode);
      const request = action(transaction.objectStore(TABLE));
      transaction.oncomplete = () => resolve(request.result);
      transaction.onerror = transaction.onabort = () => reject(transaction.error);
    });
  } finally {
    database.close();
  }
}

export async function saveRecording(accountId, blob) {
  memory.set(accountId, blob);
  await run("readwrite", (table) => table.put(blob, accountId)).catch(() => {});
}

export async function loadRecording(accountId) {
  return memory.get(accountId) ?? (await run("readonly", (table) => table.get(accountId)).catch(() => null));
}

export async function deleteRecording(accountId) {
  memory.delete(accountId);
  await run("readwrite", (table) => table.delete(accountId)).catch(() => {});
}
