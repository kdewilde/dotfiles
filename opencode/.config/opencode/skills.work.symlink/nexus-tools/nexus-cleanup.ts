#!/usr/bin/env ts-node

/**
 * Nexus Repository Manager npm Package Cleanup Tool
 *
 * This script helps clean up npm packages from a Nexus repository.
 *
 * Usage:
 *   npm run nexus-cleanup -- --help
 *   npm run nexus-cleanup -- --list --repository=npm-hosted
 *   npm run nexus-cleanup -- --delete --repository=npm-hosted --package=@scope/package --version=1.0.0
 *
 * Environment Variables:
 *   NEXUS_URL        - Base URL of your Nexus instance (e.g., https://nexus.example.com)
 *   NEXUS_USER_TOKEN - Your Nexus user token nameCode
 *   NEXUS_PASSTOKEN  - Your Nexus user token passCode
 */

import * as https from 'https';

interface NexusConfig {
  url: string;
  username: string;
  password: string;
}

interface NexusComponent {
  id: string;
  repository: string;
  format: string;
  group: string;
  name: string;
  version: string;
  assets: Array<{
    downloadUrl: string;
    path: string;
    id: string;
    repository: string;
    format: string;
  }>;
}

interface NexusSearchResponse {
  items: NexusComponent[];
  continuationToken?: string;
}

class NexusClient {
  private config: NexusConfig;
  private agent: https.Agent;

  constructor(config: NexusConfig) {
    this.config = config;
    // Create an agent that accepts self-signed certificates (common in enterprise)
    this.agent = new https.Agent({
      rejectUnauthorized: false,
    });
  }

  private async makeRequest<T>(
    method: string,
    path: string,
    body?: unknown
  ): Promise<T> {
    const url = new URL(path, this.config.url);
    const auth = Buffer.from(
      `${this.config.username}:${this.config.password}`
    ).toString('base64');

    return new Promise((resolve, reject) => {
      const options = {
        method,
        headers: {
          Authorization: `Basic ${auth}`,
          'Content-Type': 'application/json',
          Accept: 'application/json',
        },
        agent: this.agent,
      };

      const req = https.request(url, options, (res) => {
        let data = '';

        res.on('data', (chunk) => {
          data += chunk;
        });

        res.on('end', () => {
          if (res.statusCode && res.statusCode >= 200 && res.statusCode < 300) {
            try {
              resolve(data ? JSON.parse(data) : ({} as T));
            } catch (e) {
              resolve({} as T);
            }
          } else {
            reject(new Error(`HTTP ${res.statusCode}: ${data}`));
          }
        });
      });

      req.on('error', (error) => {
        reject(error);
      });

      if (body) {
        req.write(JSON.stringify(body));
      }

      req.end();
    });
  }

  async searchComponents(
    repository: string,
    packageName?: string
  ): Promise<NexusComponent[]> {
    const components: NexusComponent[] = [];
    let continuationToken: string | undefined;

    // Parse scoped package name (e.g., "@toec/header" -> group: "toec", name: "header")
    let group: string | undefined;
    let name: string | undefined;

    if (packageName) {
      if (packageName.startsWith('@')) {
        const parts = packageName.substring(1).split('/');
        if (parts.length === 2) {
          group = parts[0];
          name = parts[1];
        }
      } else {
        name = packageName;
      }
    }

    do {
      const queryParams = new URLSearchParams({
        repository,
        format: 'npm',
      });

      if (name) {
        queryParams.append('name', name);
      }

      if (continuationToken) {
        queryParams.append('continuationToken', continuationToken);
      }

      const response = await this.makeRequest<NexusSearchResponse>(
        'GET',
        `/service/rest/v1/search?${queryParams.toString()}`
      );

      // Filter by group if specified
      const filtered = group
        ? response.items.filter((item) => item.group === group)
        : response.items;

      components.push(...filtered);
      continuationToken = response.continuationToken;
    } while (continuationToken);

    return components;
  }

  async deleteComponent(componentId: string): Promise<void> {
    await this.makeRequest(
      'DELETE',
      `/service/rest/v1/components/${componentId}`
    );
  }

  async listRepositories(): Promise<
    Array<{ name: string; format: string; type: string }>
  > {
    return this.makeRequest('GET', '/service/rest/v1/repositories');
  }
}

interface CLIOptions {
  action: 'list' | 'delete' | 'help' | 'repos';
  repository?: string;
  package?: string;
  version?: string;
  dryRun?: boolean;
}

function parseArgs(): CLIOptions {
  const args = process.argv.slice(2);
  const options: CLIOptions = {
    action: 'help',
    dryRun: false,
  };

  for (const arg of args) {
    if (arg === '--help' || arg === '-h') {
      options.action = 'help';
    } else if (arg === '--list' || arg === '-l') {
      options.action = 'list';
    } else if (arg === '--delete' || arg === '-d') {
      options.action = 'delete';
    } else if (arg === '--repos') {
      options.action = 'repos';
    } else if (arg === '--dry-run') {
      options.dryRun = true;
    } else if (arg.startsWith('--repository=')) {
      options.repository = arg.split('=')[1];
    } else if (arg.startsWith('--package=')) {
      options.package = arg.split('=')[1];
    } else if (arg.startsWith('--version=')) {
      options.version = arg.split('=')[1];
    }
  }

  return options;
}

function printHelp(): void {
  console.log(`
Nexus Repository Manager npm Package Cleanup Tool

Usage:
  npm run nexus-cleanup -- [options]

Options:
  --help, -h                    Show this help message
  --repos                       List all available repositories
  --list, -l                    List packages in a repository
  --delete, -d                  Delete specific package version(s)
  --repository=<name>           Specify the repository name
  --package=<name>              Specify the package name (e.g., @scope/package)
  --version=<version>           Specify the package version to delete
  --dry-run                     Show what would be deleted without actually deleting

Environment Variables (required):
  NEXUS_URL                     Base URL of your Nexus instance
  NEXUS_USER_TOKEN              Your Nexus user token nameCode
  NEXUS_PASSTOKEN               Your Nexus user token passCode

Examples:
  # List all repositories
  npm run nexus-cleanup -- --repos

  # List all npm packages in a repository
  npm run nexus-cleanup -- --list --repository=npm-hosted

  # List versions of a specific package
  npm run nexus-cleanup -- --list --repository=npm-hosted --package=@myorg/mypackage

  # Delete a specific package version (dry run)
  npm run nexus-cleanup -- --delete --repository=npm-hosted --package=@myorg/mypackage --version=1.0.0 --dry-run

  # Delete a specific package version (actual deletion)
  npm run nexus-cleanup -- --delete --repository=npm-hosted --package=@myorg/mypackage --version=1.0.0
  `);
}

async function main(): Promise<void> {
  const options = parseArgs();

  if (options.action === 'help') {
    printHelp();
    return;
  }

  // Validate environment variables
  const config: NexusConfig = {
    url: process.env.NEXUS_URL || '',
    username: process.env.NEXUS_USER_TOKEN || '',
    password: process.env.NEXUS_PASSTOKEN || '',
  };

  if (!config.url || !config.username || !config.password) {
    console.error('Error: Missing required environment variables.');
    console.error('Please set NEXUS_URL, NEXUS_USER_TOKEN, and NEXUS_PASSTOKEN.');
    process.exit(1);
  }

  const client = new NexusClient(config);

  try {
    switch (options.action) {
      case 'repos': {
        console.log('Fetching repositories...\n');
        const repos = await client.listRepositories();
        const npmRepos = repos.filter((r) => r.format === 'npm');

        console.log('Available npm repositories:');
        for (const repo of npmRepos) {
          console.log(`  - ${repo.name} (${repo.type})`);
        }
        console.log();
        break;
      }

      case 'list': {
        if (!options.repository) {
          console.error('Error: --repository is required for --list');
          process.exit(1);
        }

        console.log(`Fetching packages from ${options.repository}...\n`);
        const components = await client.searchComponents(
          options.repository,
          options.package
        );

        if (components.length === 0) {
          console.log('No packages found.');
          break;
        }

        // Group by package name
        const grouped = new Map<string, NexusComponent[]>();
        for (const component of components) {
          const key = component.name;
          if (!grouped.has(key)) {
            grouped.set(key, []);
          }
          grouped.get(key)!.push(component);
        }

        console.log(
          `Found ${components.length} package version(s) across ${grouped.size} package(s):\n`
        );

        for (const [name, versions] of grouped) {
          console.log(`${name}:`);
          for (const version of versions.sort((a, b) =>
            b.version.localeCompare(a.version)
          )) {
            console.log(`  - ${version.version} (ID: ${version.id})`);
          }
          console.log();
        }
        break;
      }

      case 'delete': {
        if (!options.repository || !options.package || !options.version) {
          console.error(
            'Error: --repository, --package, and --version are required for --delete'
          );
          process.exit(1);
        }

        console.log(
          `Searching for ${options.package}@${options.version} in ${options.repository}...\n`
        );

        const components = await client.searchComponents(
          options.repository,
          options.package
        );

        // Parse expected package name for matching
        let expectedName = options.package;
        if (options.package.includes('/')) {
          expectedName = options.package.split('/')[1];
        }

        const matchingComponents = components.filter(
          (c) => c.name === expectedName && c.version === options.version
        );

        if (matchingComponents.length === 0) {
          console.log('No matching package version found.');
          break;
        }

        for (const component of matchingComponents) {
          const fullName = component.group
            ? `@${component.group}/${component.name}`
            : component.name;
          console.log(
            `Found: ${fullName}@${component.version} (ID: ${component.id})`
          );

          if (options.dryRun) {
            console.log('  [DRY RUN] Would delete this component');
          } else {
            console.log('  Deleting...');
            await client.deleteComponent(component.id);
            console.log('  ✓ Deleted successfully');
          }
        }

        console.log();
        break;
      }
    }
  } catch (error) {
    console.error('Error:', error instanceof Error ? error.message : error);
    process.exit(1);
  }
}

main();
