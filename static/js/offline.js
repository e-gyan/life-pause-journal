/* Life Pause Journal Offline Engine: tenant-scoped IndexedDB read cache and write sync queue. */

(function () {
  const DB_NAME = "life-pause-offline-v1";
  const DB_VERSION = 2;
  const CACHE_STORE = "kv_cache";
  const QUEUE_STORE = "sync_queue";
  const MODULE_BLOB_STORE = "bible_blobs";

  let dbPromise = null;

  function openDb() {
    if (dbPromise) return dbPromise;
    dbPromise = new Promise((resolve, reject) => {
      if (!("indexedDB" in window)) {
        reject(new Error("IndexedDB unavailable."));
        return;
      }
      const req = indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(CACHE_STORE)) {
          db.createObjectStore(CACHE_STORE, { keyPath: "key" });
        }
        if (!db.objectStoreNames.contains(QUEUE_STORE)) {
          const qs = db.createObjectStore(QUEUE_STORE, { keyPath: "id", autoIncrement: true });
          qs.createIndex("by_user", "userId", { unique: false });
        }
        if (!db.objectStoreNames.contains(MODULE_BLOB_STORE)) {
          const bs = db.createObjectStore(MODULE_BLOB_STORE, { keyPath: "key" });
          bs.createIndex("by_user", "userId", { unique: false });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
    return dbPromise;
  }

  async function withStore(storeName, mode, fn) {
    const db = await openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(storeName, mode);
      const store = tx.objectStore(storeName);
      const result = fn(store);
      tx.oncomplete = () => resolve(result && result.result !== undefined ? result.result : result);
      tx.onerror = () => reject(tx.error);
    });
  }

  function scopedKey(userId, path) {
    return `${userId || "anon"}::${path}`;
  }

  async function cachePut(userId, path, value) {
    try {
      await withStore(CACHE_STORE, "readwrite", (store) =>
        store.put({
          key: scopedKey(userId, path),
          userId: userId || "anon",
          path,
          value,
          updatedAt: Date.now(),
        })
      );
    } catch (_) {}
  }

  async function cacheGet(userId, path) {
    try {
      const rec = await withStore(CACHE_STORE, "readonly", (store) =>
        store.get(scopedKey(userId, path))
      );
      return rec ? rec.value : null;
    } catch (_) {
      return null;
    }
  }

  function coalesceKey(item) {
    if (!item || !item.path || !item.method) return null;
    if (item.path === "/api/journal/chapter" && item.method === "PUT") {
      try {
        const parsed = item.body ? JSON.parse(item.body) : {};
        if (parsed.entry_date) return `chapter:${parsed.entry_date}`;
      } catch (_) {}
    }
    if (item.path === "/api/studio/preferences" && item.method === "PATCH") {
      return "studio:preferences";
    }
    return null;
  }

  async function queueAdd(userId, item) {
    const uid = userId || "anon";
    const cKey = coalesceKey(item);
    if (cKey) {
      const existing = await queueList(uid);
      const match = existing.find((rec) => coalesceKey(rec) === cKey);
      if (match && match.id != null) {
        await queueUpdate(match.id, {
          body: item.body || null,
          label: item.label || match.label || "",
          updatedAt: Date.now(),
          lastError: "",
        });
        return match.id;
      }
    }
    return withStore(QUEUE_STORE, "readwrite", (store) =>
      store.add({
        userId: uid,
        path: item.path,
        method: item.method,
        body: item.body || null,
        label: item.label || "",
        attempts: 0,
        lastError: "",
        lastAttemptAt: null,
        createdAt: Date.now(),
      })
    );
  }

  async function queueUpdate(id, patch) {
    try {
      const db = await openDb();
      return await new Promise((resolve, reject) => {
        const tx = db.transaction(QUEUE_STORE, "readwrite");
        const store = tx.objectStore(QUEUE_STORE);
        const getReq = store.get(id);
        getReq.onsuccess = () => {
          const rec = getReq.result;
          if (!rec) return;
          store.put(Object.assign({}, rec, patch || {}));
        };
        tx.oncomplete = () => resolve(true);
        tx.onerror = () => reject(tx.error);
      });
    } catch (_) {
      return false;
    }
  }

  async function queueList(userId) {
    try {
      const db = await openDb();
      return new Promise((resolve, reject) => {
        const tx = db.transaction(QUEUE_STORE, "readonly");
        const idx = tx.objectStore(QUEUE_STORE).index("by_user");
        const req = idx.getAll(userId || "anon");
        req.onsuccess = () => resolve(req.result || []);
        req.onerror = () => reject(req.error);
      });
    } catch (_) {
      return [];
    }
  }

  async function queueDelete(id) {
    try {
      await withStore(QUEUE_STORE, "readwrite", (store) => store.delete(id));
    } catch (_) {}
  }

  async function moduleBlobPut(userId, moduleMeta, arrayBuffer) {
    const uid = userId || "anon";
    await withStore(MODULE_BLOB_STORE, "readwrite", (store) =>
      store.put({
        key: scopedKey(uid, moduleMeta.id),
        userId: uid,
        moduleId: moduleMeta.id,
        moduleType: moduleMeta.module_type || "bible",
        code: String(moduleMeta.code || "").toUpperCase(),
        name: moduleMeta.name || moduleMeta.code || "Module",
        filename: moduleMeta.filename || "",
        sizeKb: Math.max(1, Math.round((arrayBuffer.byteLength || 0) / 1024)),
        savedAt: Date.now(),
        blob: arrayBuffer,
      })
    );
  }

  async function moduleBlobGet(userId, moduleId) {
    try {
      return await withStore(MODULE_BLOB_STORE, "readonly", (store) =>
        store.get(scopedKey(userId, moduleId))
      );
    } catch (_) {
      return null;
    }
  }

  async function moduleBlobList(userId) {
    try {
      const db = await openDb();
      return await new Promise((resolve, reject) => {
        const tx = db.transaction(MODULE_BLOB_STORE, "readonly");
        const idx = tx.objectStore(MODULE_BLOB_STORE).index("by_user");
        const req = idx.getAll(userId || "anon");
        req.onsuccess = () => {
          const rows = (req.result || []).map((r) => ({
            key: r.key,
            moduleId: r.moduleId,
            moduleType: r.moduleType,
            code: r.code,
            name: r.name,
            filename: r.filename,
            sizeKb: r.sizeKb,
            savedAt: r.savedAt,
          }));
          resolve(rows);
        };
        req.onerror = () => reject(req.error);
      });
    } catch (_) {
      return [];
    }
  }

  async function moduleBlobDelete(userId, moduleId) {
    try {
      await withStore(MODULE_BLOB_STORE, "readwrite", (store) =>
        store.delete(scopedKey(userId, moduleId))
      );
    } catch (_) {}
  }

  async function clearUserOfflineData(userId) {
    try {
      const db = await openDb();
      await new Promise((resolve) => {
        const stores = [CACHE_STORE, QUEUE_STORE];
        if (db.objectStoreNames.contains(MODULE_BLOB_STORE)) stores.push(MODULE_BLOB_STORE);
        const tx = db.transaction(stores, "readwrite");
        for (const sName of stores) {
          const st = tx.objectStore(sName);
          const req = st.openCursor();
          req.onsuccess = (ev) => {
            const cursor = ev.target.result;
            if (!cursor) return;
            if (!userId || cursor.value.userId === userId) {
              cursor.delete();
            }
            cursor.continue();
          };
        }
        tx.oncomplete = () => resolve();
        tx.onerror = () => resolve();
      });
    } catch (_) {}
  }

  window.LPJOffline = {
    cachePut,
    cacheGet,
    queueAdd,
    queueUpdate,
    queueList,
    queueDelete,
    moduleBlobPut,
    moduleBlobGet,
    moduleBlobList,
    moduleBlobDelete,
    clearUserOfflineData,
  };
})();
