'use client'

import { useState, useRef, useEffect } from 'react'
import ChatInterface from '../components/ChatInterface'
import WireVizEditor from '../components/WireVizEditor'
import DiagramPreview from '../components/DiagramPreview'
import Tour from '../components/Tour'
import WelcomeBanner from '../components/WelcomeBanner'

const defaultYaml = ``

export default function Home() {
  const [yamlContent, setYamlContent] = useState(defaultYaml)
  const [isChatCollapsed, setIsChatCollapsed] = useState(false)
  const [showTour, setShowTour] = useState(false)
  const [showWelcome, setShowWelcome] = useState(false)
  const [isInitialized, setIsInitialized] = useState(false)
  const [mobileActiveTab, setMobileActiveTab] = useState<'chat' | 'editor' | 'preview'>('chat')
  const isUpdatingFromChat = useRef(false)

  // Tour management
  useEffect(() => {
    // Check if user has seen the tour before
    const hasSeenTour = localStorage.getItem('wireviz-tour-completed')
    if (!hasSeenTour) {
      // Show welcome banner for new users
      setShowWelcome(true)
    }
    setIsInitialized(true)
  }, [])

  const handleTourComplete = () => {
    localStorage.setItem('wireviz-tour-completed', 'true')
    setShowTour(false)
    setShowWelcome(false)
  }

  const handleTourSkip = () => {
    localStorage.setItem('wireviz-tour-completed', 'true')
    setShowTour(false)
    setShowWelcome(false)
  }

  const startTour = () => {
    setShowTour(true)
    setShowWelcome(false)
  }

  const handleWelcomeDismiss = () => {
    setShowWelcome(false)
  }

  // Development helper to reset tour state
  const resetTour = () => {
    localStorage.removeItem('wireviz-tour-completed')
    setShowWelcome(true)
    setShowTour(false)
  }

  const handleYamlChange = (yaml: string) => {
    console.log('YAML changed by user:', yaml)
    setYamlContent(yaml)
  }

  const handleChatYamlGenerated = (yaml: string) => {
    console.log('YAML generated from chat:', yaml)
    if (yaml && yaml.trim()) {
      setYamlContent(yaml)
      // On mobile, automatically switch to editor tab when YAML is generated
      if (window.innerWidth < 1024) { // lg breakpoint
        setMobileActiveTab('editor')
      }
    }
  }

  const toggleChat = () => {
    setIsChatCollapsed(!isChatCollapsed)
  }

  return (
    <div className="h-screen flex flex-col bg-gray-900">
      {/* Developer-friendly Header */}
      <header className="bg-gray-800 border-b border-gray-700 shadow-sm p-2 sm:p-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-2 sm:space-x-4">
            <div className="w-8 h-8 sm:w-10 sm:h-10 bg-gray-600 rounded-lg flex items-center justify-center">
              <span className="text-white font-bold text-sm sm:text-lg">W</span>
            </div>
            <div>
              <h1 className="text-lg sm:text-xl font-bold text-white font-mono">
                WireViz Editor
              </h1>
              <p className="text-gray-400 text-xs sm:text-sm font-medium hidden sm:block">Visual Wiring Configuration Tool</p>
            </div>
          </div>
          <div className="flex items-center space-x-1 sm:space-x-3">
            {isInitialized && (
              <button
                onClick={startTour}
                className="flex items-center space-x-1 sm:space-x-2 px-2 sm:px-3 py-2 bg-purple-600 hover:bg-purple-700 rounded-lg text-xs sm:text-sm font-medium text-white transition-all duration-200"
                title="Take a guided tour"
              >
                <span>🎯</span>
                <span className="hidden sm:inline">Tour</span>
              </button>
            )}
            <button
              onClick={toggleChat}
              className={`flex items-center space-x-1 sm:space-x-2 px-2 sm:px-4 py-2 rounded-lg text-xs sm:text-sm font-medium transition-all duration-200 ${
                isChatCollapsed 
                  ? 'bg-blue-600 hover:bg-blue-700 text-white' 
                  : 'bg-gray-700 hover:bg-gray-600 text-gray-300'
              }`}
            >
              <span>🤖</span>
              <span className="hidden sm:inline">{isChatCollapsed ? 'Show AI Chat' : 'Hide Chat'}</span>
              <span className="sm:hidden">{isChatCollapsed ? 'Chat' : 'Chat'}</span>
            </button>
            <div className="bg-gray-700 border border-gray-600 rounded-lg px-2 sm:px-3 py-2 text-xs sm:text-sm text-gray-300 font-medium hidden md:block">
              Live Preview
            </div>
          </div>
        </div>
      </header>
      
      {/* Welcome Banner for new users */}
      {showWelcome && (
        <WelcomeBanner 
          onStartTour={startTour}
          onDismiss={handleWelcomeDismiss}
        />
      )}
      
      {/* Desktop Layout - Perfect 3-column layout */}
      <div className="hidden lg:flex flex-1 gap-4 p-4 min-h-0">
        {/* Chat Interface */}
        {!isChatCollapsed && (
          <div className="w-80 h-full bg-gray-800 rounded-lg shadow-lg border border-gray-700 overflow-hidden transition-all duration-300">
            <ChatInterface 
              onYamlGenerated={handleChatYamlGenerated} 
              currentYaml={yamlContent}
            />
          </div>
        )}
        
        {/* Editor - Dynamic width based on chat state */}
        <div className={`h-full bg-gray-800 rounded-lg shadow-lg border border-gray-700 overflow-hidden transition-all duration-300 ${
          isChatCollapsed ? 'w-1/2' : 'flex-1'
        }`}>
          <WireVizEditor 
            yamlContent={yamlContent}
            onYamlChange={handleYamlChange} 
          />
        </div>
        
        {/* Preview - Dynamic width based on chat state */}
        <div className={`h-full bg-gray-800 rounded-lg shadow-lg border border-gray-700 overflow-hidden transition-all duration-300 ${
          isChatCollapsed ? 'w-1/2' : 'flex-1'
        }`}>
          <DiagramPreview yamlContent={yamlContent} />
        </div>
      </div>

      {/* Mobile Layout - Clean vertical stack with tabs */}
      <div className="lg:hidden flex-1 flex flex-col min-h-0">
        {/* Mobile Tab Navigation */}
        <div className="flex bg-gray-800 border-b border-gray-700">
          <button
            onClick={() => setMobileActiveTab('chat')}
            data-mobile-tab="chat"
            className={`flex-1 flex items-center justify-center space-x-2 py-3 px-4 text-sm font-medium transition-colors ${
              mobileActiveTab === 'chat' 
                ? 'bg-blue-600 text-white border-b-2 border-blue-400' 
                : 'text-gray-300 hover:text-white hover:bg-gray-700'
            }`}
          >
            <span>🤖</span>
            <span>Chat</span>
          </button>
          <button
            onClick={() => setMobileActiveTab('editor')}
            data-mobile-tab="editor"
            className={`flex-1 flex items-center justify-center space-x-2 py-3 px-4 text-sm font-medium transition-colors ${
              mobileActiveTab === 'editor' 
                ? 'bg-green-600 text-white border-b-2 border-green-400' 
                : 'text-gray-300 hover:text-white hover:bg-gray-700'
            }`}
          >
            <span>📝</span>
            <span>Editor</span>
          </button>
          <button
            onClick={() => setMobileActiveTab('preview')}
            data-mobile-tab="preview"
            className={`flex-1 flex items-center justify-center space-x-2 py-3 px-4 text-sm font-medium transition-colors ${
              mobileActiveTab === 'preview' 
                ? 'bg-purple-600 text-white border-b-2 border-purple-400' 
                : 'text-gray-300 hover:text-white hover:bg-gray-700'
            }`}
          >
            <span>👁️</span>
            <span>Preview</span>
          </button>
        </div>

        {/* Mobile Content Area */}
        <div className="flex-1 bg-gray-800 overflow-hidden">
          {mobileActiveTab === 'chat' && (
            <ChatInterface 
              onYamlGenerated={handleChatYamlGenerated} 
              currentYaml={yamlContent}
            />
          )}
          {mobileActiveTab === 'editor' && (
            <WireVizEditor 
              yamlContent={yamlContent}
              onYamlChange={handleYamlChange} 
            />
          )}
          {mobileActiveTab === 'preview' && (
            <DiagramPreview yamlContent={yamlContent} />
          )}
        </div>
      </div>
      
      {/* Footer */}
      <footer className="bg-gray-800 border-t border-gray-700 p-3 text-center">
        <p className="text-gray-400 text-sm font-mono">
          Made with ❤️ with Claude Code by Vamsi
        </p>
      </footer>
      
      {/* Tour Component */}
      <Tour 
        isVisible={showTour}
        onComplete={handleTourComplete}
        onSkip={handleTourSkip}
      />
    </div>
  )
}
