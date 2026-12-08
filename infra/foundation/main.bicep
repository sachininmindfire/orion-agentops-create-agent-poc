targetScope = 'subscription'

@description('Azure region for both Dev resource groups and the shared workspace.')
param location string

@description('Dedicated resource group for this POC foundation.')
param foundationResourceGroupName string

@description('Dedicated resource group for this POC workload.')
param workloadResourceGroupName string

@description('Globally unique Log Analytics workspace name.')
param logAnalyticsWorkspaceName string

resource foundationGroup 'Microsoft.Resources/resourceGroups@2022-09-01' = {
  name: foundationResourceGroupName
  location: location
  tags: {
    workload: 'hr-leave-poc'
    environment: 'dev'
    owner: 'platform'
  }
}

resource workloadGroup 'Microsoft.Resources/resourceGroups@2022-09-01' = {
  name: workloadResourceGroupName
  location: location
  tags: {
    workload: 'hr-leave-poc'
    environment: 'dev'
    owner: 'workload'
  }
}

module monitoring 'monitoring.bicep' = {
  name: 'hr-dev-foundation-monitoring'
  scope: foundationGroup
  params: {
    location: location
    workspaceName: logAnalyticsWorkspaceName
  }
}

output foundationResourceGroupId string = foundationGroup.id
output workloadResourceGroupId string = workloadGroup.id
output logAnalyticsWorkspaceId string = monitoring.outputs.workspaceId
