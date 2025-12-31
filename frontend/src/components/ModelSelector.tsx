'use client'

import { useState, useEffect } from 'react'
import { Settings, Check, ChevronDown } from 'lucide-react'
import { apiRequest } from '../utils/api'

interface ModelSelectorProps {
  onModelChange?: (provider: string, model: string) => void
}

interface ModelInfo {
  models: Record<string, string[]>
  current_provider: string
  current_model: string
}

export default function ModelSelector({ onModelChange }: ModelSelectorProps) {
  const [isOpen, setIsOpen] = useState(false)
  const [modelInfo, setModelInfo] = useState<ModelInfo | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    fetchModels()
  }, [])

  const fetchModels = async () => {
    try {
      const response = await apiRequest('/api/models')
      const data = await response.json()
      setModelInfo(data)
    } catch (error) {
      console.error('Failed to fetch models:', error)
    }
  }

  const handleModelSelect = async (provider: string, model: string) => {
    setLoading(true)
    try {
      const response = await apiRequest('/api/set-model', {
        method: 'POST',
        body: JSON.stringify({ provider, model }),
      })

      if (response.ok) {
        const data = await response.json()
        setModelInfo(prev => prev ? {
          ...prev,
          current_provider: data.current_provider,
          current_model: data.current_model
        } : null)
        onModelChange?.(provider, model)
      }
    } catch (error) {
      console.error('Failed to set model:', error)
    } finally {
      setLoading(false)
      setIsOpen(false)
    }
  }

  const getProviderIcon = (provider: string) => {
    const icons: Record<string, string> = {
      groq: '⚡',
      moonshot: '🌙'
    }
    return icons[provider] || '🤖'
  }

  const getProviderName = (provider: string) => {
    const names: Record<string, string> = {
      groq: 'Groq',
      moonshot: 'Moonshot AI'
    }
    return names[provider] || provider
  }

  if (!modelInfo) {
    return (
      <div className="relative">
        <button className="flex items-center space-x-2 px-3 py-2 bg-gray-700 hover:bg-gray-600 rounded-md text-gray-300 text-sm transition-colors">
          <Settings size={16} />
          <span>Loading...</span>
        </button>
      </div>
    )
  }

  return (
    <div className="relative">
      <button
        onClick={() => setIsOpen(!isOpen)}
        disabled={loading}
        className="flex items-center space-x-2 px-3 py-2 bg-gray-700 hover:bg-gray-600 rounded-md text-gray-300 text-sm transition-colors disabled:opacity-50"
      >
        <span className="text-base">
          {getProviderIcon(modelInfo.current_provider)}
        </span>
        <span className="font-mono">
          {getProviderName(modelInfo.current_provider)} - {modelInfo.current_model}
        </span>
        <ChevronDown 
          size={16} 
          className={`transform transition-transform ${isOpen ? 'rotate-180' : ''}`}
        />
      </button>

      {isOpen && (
        <div className="absolute top-full right-0 mt-1 bg-gray-800 border border-gray-600 rounded-md shadow-lg z-50 min-w-64">
          <div className="p-2">
            <div className="text-xs text-gray-400 uppercase tracking-wide font-semibold mb-2">
              Select AI Model
            </div>
            {Object.entries(modelInfo.models).map(([provider, models]) => (
              <div key={provider} className="mb-3 last:mb-0">
                <div className="text-xs text-gray-300 font-medium mb-1 flex items-center space-x-1">
                  <span>{getProviderIcon(provider)}</span>
                  <span>{getProviderName(provider)}</span>
                </div>
                {models.map((model) => (
                  <button
                    key={`${provider}-${model}`}
                    onClick={() => handleModelSelect(provider, model)}
                    disabled={loading}
                    className="w-full text-left px-3 py-2 text-sm text-gray-200 hover:bg-gray-700 rounded flex items-center justify-between group transition-colors disabled:opacity-50"
                  >
                    <span className="font-mono text-xs">{model}</span>
                    {modelInfo.current_provider === provider && modelInfo.current_model === model && (
                      <Check size={14} className="text-green-400" />
                    )}
                  </button>
                ))}
              </div>
            ))}
          </div>
        </div>
      )}

      {isOpen && (
        <div 
          className="fixed inset-0 z-40" 
          onClick={() => setIsOpen(false)}
        />
      )}
    </div>
  )
}