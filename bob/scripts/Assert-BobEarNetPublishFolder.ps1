#Requires -Version 5.1
<#
.SYNOPSIS
  FR #14482: verify a staged ear-net publish folder before hotpatching ircBob.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$PublishDir,
    [string]$RuntimeFrameworkVersion = '8.0.31'
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'BobEarNet-PublishAssert.ps1')
Assert-BobEarNetPublishFolder -PublishDir $PublishDir -RuntimeFrameworkVersion $RuntimeFrameworkVersion