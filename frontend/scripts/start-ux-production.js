const { cpSync, existsSync } = require('fs')
const { join } = require('path')

const root = join(__dirname, '..')
const standalone = join(root, '.next', 'standalone')

if (!existsSync(join(standalone, 'server.js'))) {
  throw new Error('Standalone build not found. Run npm run build before production UX tests.')
}

cpSync(join(root, '.next', 'static'), join(standalone, '.next', 'static'), {
  recursive: true,
  force: true,
})
cpSync(join(root, 'public'), join(standalone, 'public'), {
  recursive: true,
  force: true,
})

process.env.PORT = process.env.PORT || '4012'
require(join(standalone, 'server.js'))
