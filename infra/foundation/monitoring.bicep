param location string
param workspaceName string

resource workspace 'Microsoft.OperationalInsights/workspaces@2022-10-01' = {
  name: workspaceName
  location: location
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
  }
  tags: {
    workload: 'hr-leave-poc'
    environment: 'dev'
  }
}

output workspaceId string = workspace.id
