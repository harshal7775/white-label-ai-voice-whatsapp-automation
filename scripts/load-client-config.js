const fs = require("fs");
const path = require("path");

const ROOT = path.resolve(__dirname, "..");
const CLIENTS_DIR = path.join(ROOT, "clients");

function readJson(filePath) {
  return JSON.parse(fs.readFileSync(filePath, "utf8"));
}

function findClientConfig(agencyId, clientId) {
  const explicitPath = process.env.CLIENT_CONFIG_PATH;
  if (explicitPath) {
    const fullPath = path.isAbsolute(explicitPath)
      ? explicitPath
      : path.join(ROOT, explicitPath);
    return { path: fullPath, config: readJson(fullPath) };
  }

  const clientFolders = fs
    .readdirSync(CLIENTS_DIR, { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map((entry) => path.join(CLIENTS_DIR, entry.name));

  for (const folder of clientFolders) {
    const candidates = ["client-config.json", "client-config.json.example"];
    for (const filename of candidates) {
      const configPath = path.join(folder, filename);
      if (!fs.existsSync(configPath)) continue;
      const config = readJson(configPath);
      if (config.agency_id === agencyId && config.client_id === clientId) {
        return { path: configPath, config };
      }
    }
  }

  throw new Error(
    `No client config found for agency_id=${agencyId}, client_id=${clientId}`
  );
}

module.exports = { ROOT, readJson, findClientConfig };

