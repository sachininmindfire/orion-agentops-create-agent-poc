targetScope = 'resourceGroup'

@description('Region that supports the chosen model, Foundry, Container Apps and APIM Developer.')
param location string
param foundationResourceGroupName string
param logAnalyticsWorkspaceName string
param apimPublisherEmail string
param sqlAdminObjectId string
param sqlAdminLogin string
@allowed([
  'User'
  'Group'
  'Application'
])
param sqlAdminPrincipalType string = 'Group'
param modelName string = 'gpt-4.1-mini'
param modelVersion string = '2025-04-14'
param modelDeploymentName string = 'gpt-4.1-mini'
@minValue(1)
param modelCapacity int = 10
@description('Explicit SQL firewall ranges. Empty denies all IPs; never add 0.0.0.0 or a wide range for this POC.')
param sqlAllowedIpRanges array = []
@description('Optional HTTPS origin of the deployed HR API, without a trailing slash. Empty does not configure an APIM route.')
param apiBackendUrl string = ''

var suffix = uniqueString(subscription().id, resourceGroup().id)
var tags = {
  workload: 'hr-leave-poc'
  environment: 'dev'
}

resource workspace 'Microsoft.OperationalInsights/workspaces@2022-10-01' existing = {
  name: logAnalyticsWorkspaceName
  scope: resourceGroup(foundationResourceGroupName)
}

resource runtimeIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-hr-dev-${suffix}'
  location: location
  tags: tags
}

resource containerEnvironment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'cae-hr-dev-${suffix}'
  location: location
  tags: tags
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: workspace.properties.customerId
        sharedKey: workspace.listKeys().primarySharedKey
      }
    }
  }
}

resource foundry 'Microsoft.CognitiveServices/accounts@2025-06-01' = {
  name: 'aihrdev${suffix}'
  location: location
  kind: 'AIServices'
  sku: {
    name: 'S0'
  }
  identity: {
    type: 'SystemAssigned'
  }
  tags: tags
  properties: {
    allowProjectManagement: true
    customSubDomainName: 'aihrdev${suffix}'
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
  }
}

resource project 'Microsoft.CognitiveServices/accounts/projects@2025-06-01' = {
  parent: foundry
  name: 'hr-dev'
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    displayName: 'HR Leave Dev'
    description: 'Synthetic-data HR Leave Assistant POC'
  }
}

resource model 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = {
  parent: foundry
  name: modelDeploymentName
  sku: {
    name: 'GlobalStandard'
    capacity: modelCapacity
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: modelName
      version: modelVersion
    }
    versionUpgradeOption: 'NoAutoUpgrade'
  }
}

resource sqlServer 'Microsoft.Sql/servers@2023-08-01' = {
  name: 'sql-hr-dev-${suffix}'
  location: location
  tags: tags
  properties: {
    version: '12.0'
    minimalTlsVersion: '1.2'
    publicNetworkAccess: 'Enabled'
    administrators: {
      administratorType: 'ActiveDirectory'
      azureADOnlyAuthentication: true
      login: sqlAdminLogin
      principalType: sqlAdminPrincipalType
      sid: sqlAdminObjectId
      tenantId: subscription().tenantId
    }
  }
}

resource sqlDatabase 'Microsoft.Sql/servers/databases@2023-08-01' = {
  parent: sqlServer
  name: 'hr-leave-dev'
  location: location
  sku: {
    name: 'Basic'
    tier: 'Basic'
  }
  tags: tags
}

resource sqlFirewall 'Microsoft.Sql/servers/firewallRules@2023-08-01' = [for rule in sqlAllowedIpRanges: {
  parent: sqlServer
  name: rule.name
  properties: {
    startIpAddress: rule.startIpAddress
    endIpAddress: rule.endIpAddress
  }
}]

resource connection 'Microsoft.CognitiveServices/accounts/projects/connections@2025-06-01' = {
  parent: project
  name: 'hr-db-ro'
  properties: {
    category: 'AzureSqlDb'
    authType: 'AAD'
    target: 'https://${sqlServer.properties.fullyQualifiedDomainName}/${sqlDatabase.name}'
    isSharedToAll: false
  }
}

resource apim 'Microsoft.ApiManagement/service@2024-05-01' = {
  name: 'apim-hr-dev-${suffix}'
  location: location
  sku: {
    name: 'Developer'
    capacity: 1
  }
  tags: tags
  properties: {
    publisherEmail: apimPublisherEmail
    publisherName: 'HR Leave POC'
    publicNetworkAccess: 'Enabled'
    virtualNetworkType: 'None'
  }
}

resource hrApi 'Microsoft.ApiManagement/service/apis@2024-05-01' = if (!empty(apiBackendUrl)) {
  parent: apim
  name: 'hr-leave'
  properties: {
    displayName: 'HR Leave Assistant'
    path: 'hr'
    protocols: [
      'https'
    ]
    serviceUrl: apiBackendUrl
    subscriptionRequired: false
  }
}

resource askOperation 'Microsoft.ApiManagement/service/apis/operations@2024-05-01' = if (!empty(apiBackendUrl)) {
  parent: hrApi
  name: 'ask'
  properties: {
    displayName: 'Ask HR Leave Assistant'
    method: 'POST'
    urlTemplate: '/v1/ask'
    responses: []
  }
}

output foundryResourceId string = foundry.id
output foundryProjectId string = project.id
output foundryProjectEndpoint string = 'https://${foundry.properties.customSubDomainName}.services.ai.azure.com/api/projects/${project.name}'
output modelDeploymentName string = model.name
output foundryConnectionName string = connection.name
output sqlServerName string = sqlServer.name
output sqlServerFqdn string = sqlServer.properties.fullyQualifiedDomainName
output sqlDatabaseName string = sqlDatabase.name
output runtimeIdentityId string = runtimeIdentity.id
output runtimeIdentityPrincipalId string = runtimeIdentity.properties.principalId
output runtimeIdentityClientId string = runtimeIdentity.properties.clientId
output containerEnvironmentId string = containerEnvironment.id
output apimGatewayUrl string = apim.properties.gatewayUrl
output hrApiRouteConfigured bool = !empty(apiBackendUrl)
